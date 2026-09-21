from __future__ import annotations

import copy
import importlib.util
import inspect
import io
import json
import pickle
from concurrent.futures import Future
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/physics/t1_de_global_search_g5_w8_cross_generator_v0.1.json"
RUNNER = ROOT / "scripts/experiments/run_t1_de_global_search_g5_w8_cross_generator_v01.py"
SPEC = importlib.util.spec_from_file_location("t1_de_global_g5_w8_v01", RUNNER)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("zero-evolution tests must not simulate traffic")

    monkeypatch.setattr(runner.BASE, "_execute_ltm", forbidden)
    monkeypatch.setattr(
        runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden
    )


def test_contract_reconstructs_new_cohorts_and_freezes_budget() -> None:
    config = _config()
    validated = runner._validate_contract(config)
    assert [
        row["reference_id"] for row in validated["development_references"]
    ] == [
        f"DE_GLOBAL_DEVELOPMENT::G{profile:02d}::{mechanism}"
        for profile in range(1, 6)
        for mechanism in runner.MECHANISMS
    ]
    assert [
        row["reference_id"] for row in validated["validation_references"]
    ] == [
        f"DE_GLOBAL_VALIDATION::W{profile:02d}::{mechanism}"
        for profile in range(1, 9)
        for mechanism in runner.MECHANISMS
    ]
    assert config["execution_budget"]["complete_development"] == runner._expected_budget(
        5, [2, 26, 15, 120]
    )
    assert config["execution_budget"]["validation_increment"] == runner._expected_budget(
        8, [2, 26, 15, 120]
    )


def test_fractional_w_supply_reference_times_are_not_truncated() -> None:
    config = _config()
    validated = runner._validate_contract(config)
    downstream = runner.BASE.PARENT_RUNNER
    parent_config = validated["base_context"]["parent_config"]
    for profile in config["validation_profiles"]:
        arm = downstream._supply_ctm_arm(parent_config, profile)
        start = float(profile["recovery_start_seconds"])
        duration = float(profile["recovery_duration_seconds"])
        assert arm["plateau_end_seconds"] == start
        assert arm["recovery_end_seconds"] == start + duration


def test_search_interface_cannot_receive_truth_definition_or_full_reference() -> None:
    validated = runner._validate_contract(_config())
    assert runner.SearchInput._fields == (
        "candidate_mechanism",
        "available_flat_indices",
        "reference_available_vehicles",
    )
    assert runner.SearchRuntime._fields == (
        "budget",
        "trajectory_cache",
        "cache_stats",
    )
    assert tuple(inspect.signature(runner._run_de_search).parameters) == (
        "search_contract",
        "search_context",
        "search_input",
        "runtime",
    )
    search_context = validated["search_context"]
    assert set(search_context) == {
        "config",
        "parent_config",
        "base_config",
        "source_column_indices",
    }
    assert "development_truth_profiles" not in search_context["config"]
    assert "off_grid_truth_profiles" not in search_context["config"]
    assert "references" not in search_context
    assert set(search_context["parent_config"]) == {
        "base_physics",
        "finite_profile_space",
        "mechanism_library",
        "simulation",
        "physical_validity",
        "observation_operator",
    }
    assert set(search_context["parent_config"]["mechanism_library"]) == {
        "flow_equivalent_demand_contraction"
    }
    assert set(search_context["base_config"]) == {"fundamental_diagram", "network"}


def test_initial_population_reflection_and_tie_selection_are_exact() -> None:
    search = _config()["search_contract"]
    population = runner._initial_population(search)
    assert population.shape == (64, 3)
    assert all(len(np.unique(population[:, axis])) == 64 for axis in range(3))
    reflected = runner._triangular_reflect(
        np.asarray([-2.2, -0.2, 0.0, 1.0, 1.2, 2.2])
    )
    assert np.allclose(reflected, [0.2, 0.2, 0.0, 1.0, 0.8, 0.2])
    old = np.asarray([[0.5, 0.5, 0.5], [0.2, 0.2, 0.2]])
    trial = np.asarray([[0.4, 0.9, 0.9], [0.3, 0.1, 0.1]])
    selected, residuals = runner._synchronous_select(
        old, np.asarray([1.0, 1.0]), trial, np.asarray([1.0, 1.0])
    )
    assert np.array_equal(selected, np.asarray([trial[0], old[1]]))
    assert np.array_equal(residuals, [1.0, 1.0])


def test_de_uses_same_pcg64_stream_and_never_stops_before_4096() -> None:
    search = _config()["search_contract"]
    first_points: list[tuple[float, float, float]] = []
    second_points: list[tuple[float, float, float]] = []
    first = runner._run_de_core(search, lambda point: first_points.append(point) or 0.0)
    second = runner._run_de_core(search, lambda point: second_points.append(point) or 0.0)
    assert first["objective_evaluation_count"] == 4096
    assert second["objective_evaluation_count"] == 4096
    assert first_points == second_points
    assert first == second
    assert first["finite_feasible_set_nonempty"] is True


def test_search_counts_requests_and_objectives_even_when_cache_hits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    budget = runner._empty_budget()
    cache: dict = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}

    def fake_cached_ltm(
        _: dict,
        mechanism: str,
        profile: dict,
        *,
        cache: dict,
        budget: dict,
        cache_stats: dict,
        request_kind: str,
    ) -> dict:
        assert request_kind == "GLOBAL"
        budget["global_candidate_request_count"] += 1
        key = runner.BASE._profile_cache_key(mechanism, profile)
        cache_stats["requests"] += 1
        if key in cache:
            cache_stats["hits"] += 1
            return cache[key]
        cache_stats["misses"] += 1
        budget["ltm_run_count"] += 1
        observations = np.zeros((40, 3), dtype=np.float64)
        record = {"observations": observations, "physical": {}, "origins": {"GLOBAL"}}
        cache[key] = record
        return record

    monkeypatch.setattr(runner.BASE, "_cached_ltm", fake_cached_ltm)
    result = runner._run_de_search(
        config["search_contract"],
        validated["search_context"],
        runner.SearchInput(runner.MECHANISMS[0], (0, 5), (0.0, 0.0)),
        runner.SearchRuntime(budget, cache, cache_stats),
    )
    assert result["objective_evaluation_count"] == 4096
    assert budget["search_count"] == 1
    assert budget["global_candidate_request_count"] == 4096
    assert budget["global_exact_objective_evaluation_count"] == 4096
    assert budget["search_available_component_comparison_count"] == 8192
    assert cache_stats["requests"] == 4096
    assert cache_stats["hits"] + cache_stats["misses"] == 4096
    assert budget["ltm_run_count"] == cache_stats["misses"] == len(cache)


def test_reference_stage_finishes_all_conditions_after_negative_first_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    state = runner.ReferenceState(validated["validation_references"][0])
    state.reference_observations = np.zeros((40, 3), dtype=np.float64)
    calls: list[tuple[str, int]] = []

    def fake_search(
        _: dict,
        __: dict,
        search_input: runner.SearchInput,
        runtime: runner.SearchRuntime,
    ) -> dict:
        assert not isinstance(runtime, runner.ReferenceState)
        calls.append((search_input.candidate_mechanism, len(search_input.available_flat_indices)))
        return {
            "finite_feasible_set_nonempty": False,
            "minimum_residual_vehicles": 1.0,
        }

    monkeypatch.setattr(runner, "_run_de_search", fake_search)
    conditions = runner._condition_order(config)
    runner._run_reference_search_stage(
        config,
        validated,
        state,
        stage="TEST_ALL_CONDITIONS",
        conditions=conditions,
        log_handle=io.StringIO(),
    )
    assert len(state.rows) == 4
    assert len(calls) == 8
    assert [count for _, count in calls[::2]] == [26, 2, 15, 120]
    assert all(row["status"] == config["row_status"]["both_mechanisms_empty"] for row in state.rows)
    runner._close_stage_cache(state)


def test_reference_process_worker_closes_cache_before_return(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    state = runner.ReferenceState(validated["development_references"][0])

    def fake_stage(
        _: dict,
        __: dict,
        worker_state: runner.ReferenceState,
        *,
        stage: str,
        conditions: tuple[tuple[str, int], ...],
        log_handle: io.StringIO,
    ) -> None:
        assert conditions == (("sparse_async", 3600),)
        runner._open_stage_cache(worker_state, stage)
        assert worker_state.active_cache is not None
        assert worker_state.active_cache_stats is not None
        worker_state.active_cache[(runner.MECHANISMS[0], 0.1, 0.2, 0.3)] = {
            "observations": np.zeros((40, 3), dtype=np.float64)
        }
        worker_state.active_cache_stats.update({"requests": 1, "hits": 0, "misses": 1})
        worker_state.rows.append({"reference_id": worker_state.definition["reference_id"]})
        runner._log(log_handle, "STUB_STAGE_COMPLETED")

    monkeypatch.setattr(runner, "_run_reference_search_stage", fake_stage)
    task = runner._reference_process_task(
        operation="SEARCH",
        config=config,
        validated=validated,
        state=state,
        stage="TEST_PROCESS_SEARCH",
        conditions=(("sparse_async", 3600),),
    )
    transported = pickle.loads(pickle.dumps(task, protocol=5))
    outcome = runner._run_reference_process_task(transported)
    returned = runner._reference_state_from_payload(outcome["state"])
    assert outcome["ok"] is True
    assert returned.active_cache is None
    assert returned.cache_summaries == [
        {
            "stage": "TEST_PROCESS_SEARCH",
            "requests": 1,
            "hits": 0,
            "misses": 1,
            "unique_ltm_trajectory_count": 1,
        }
    ]
    assert state.rows == []
    assert any("STUB_STAGE_COMPLETED" in line for line in outcome["log_lines"])


def test_reference_process_worker_preserves_physical_failure_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    state = runner.ReferenceState(validated["development_references"][0])

    def fake_failure(
        _: dict,
        __: dict,
        worker_state: runner.ReferenceState,
        **___: object,
    ) -> None:
        runner._open_stage_cache(worker_state, "TEST_PROCESS_FAILURE")
        assert worker_state.active_cache_stats is not None
        worker_state.active_cache_stats.update({"requests": 1, "hits": 0, "misses": 1})
        raise runner.PhysicalInvalidity("stub physical failure")

    monkeypatch.setattr(runner, "_run_reference_search_stage", fake_failure)
    outcome = runner._run_reference_process_task(
        runner._reference_process_task(
            operation="SEARCH",
            config=config,
            validated=validated,
            state=state,
            stage="TEST_PROCESS_FAILURE",
            conditions=(("sparse_async", 3600),),
        )
    )
    returned = runner._reference_state_from_payload(outcome["state"])
    assert outcome["ok"] is False
    assert outcome["physical"] is True
    assert outcome["error_type"] == "PhysicalInvalidity"
    assert outcome["error"] == "stub physical failure"
    assert returned.cache_summaries[-1] == {
        "stage": "TEST_PROCESS_FAILURE",
        "requests": 1,
        "hits": 0,
        "misses": 1,
        "unique_ltm_trajectory_count": 0,
        "completed": False,
    }


def test_reference_process_barrier_uses_picklable_payload_and_preserves_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    states = [runner.ReferenceState({"reference_id": f"R{i:02d}"}) for i in range(10)]
    submitted: list[dict] = []

    class InlineProcessPool:
        def __init__(self, *, max_workers: int, mp_context: object) -> None:
            assert max_workers == 10
            assert mp_context is process_context

        def __enter__(self) -> "InlineProcessPool":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def submit(self, function: object, task: dict) -> Future:
            assert function is fake_worker
            transported = pickle.loads(pickle.dumps(task, protocol=5))
            submitted.append(transported)
            future: Future = Future()
            future.set_result(fake_worker(transported))
            return future

    def fake_worker(task: dict) -> dict:
        state_payload = task["state"]
        reference_id = state_payload["definition"]["reference_id"]
        state_payload["public_reference"] = {"worker_reference_id": reference_id}
        return {
            "ok": True,
            "reference_id": reference_id,
            "state": state_payload,
            "log_lines": [],
        }

    process_context = object()
    monkeypatch.setattr(runner, "ProcessPoolExecutor", InlineProcessPool)
    monkeypatch.setattr(runner, "get_context", lambda method: process_context if method == "fork" else None)
    monkeypatch.setattr(runner, "_run_reference_process_task", fake_worker)

    runner._parallel_apply(
        states,
        10,
        operation="SEARCH",
        config=config,
        validated=validated,
        stage="TEST_GLOBAL_BARRIER",
        conditions=(("sparse_async", 3600),),
        log_handle=runner._LockedWriter(io.StringIO()),
    )
    assert len(submitted) == 10
    assert all(set(task["validated"]) == {"reference_context", "search_context", "masks"} for task in submitted)
    assert all(set(task["validated"]["reference_context"]) == {
        "public_config",
        "config",
        "base_config",
        "ctm_parent_config",
        "source_column_indices",
    } for task in submitted)
    assert [state.definition["reference_id"] for state in states] == [
        f"R{i:02d}" for i in range(10)
    ]
    assert [state.public_reference["worker_reference_id"] for state in states] == [
        f"R{i:02d}" for i in range(10)
    ]
    assert len({id(state.budget) for state in states}) == 10

    conditions = (("A", 1), ("B", 2))
    for state in states[:2]:
        for design, issue_time in reversed(conditions):
            state.rows.append(
                {
                    "reference_id": state.definition["reference_id"],
                    "information_design": design,
                    "issue_time_seconds": issue_time,
                    "mechanism_searches": {mechanism: {} for mechanism in runner.MECHANISMS},
                }
            )
    ordered = runner._assert_matrix(states[:2], conditions, require_truth=False)
    assert [(row["reference_id"], row["information_design"]) for row in ordered] == [
        ("R00", "A"),
        ("R00", "B"),
        ("R01", "A"),
        ("R01", "B"),
    ]


def test_reference_process_failure_returns_state_and_original_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    states = [runner.ReferenceState({"reference_id": "R00"})]

    class InlineProcessPool:
        def __init__(self, *, max_workers: int, mp_context: object) -> None:
            assert max_workers == 1

        def __enter__(self) -> "InlineProcessPool":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def submit(self, _: object, task: dict) -> Future:
            task["state"]["budget"]["search_count"] = 7
            future: Future = Future()
            future.set_result(
                {
                    "ok": False,
                    "reference_id": "R00",
                    "state": task["state"],
                    "log_lines": [],
                    "error_type": "PhysicalInvalidity",
                    "error": "stub process physics",
                    "physical": True,
                }
            )
            return future

    monkeypatch.setattr(runner, "ProcessPoolExecutor", InlineProcessPool)
    monkeypatch.setattr(runner, "get_context", lambda _: object())
    with pytest.raises(runner.ReferenceProcessFailure) as captured:
        runner._parallel_apply(
            states,
            1,
            operation="SEARCH",
            config=config,
            validated=validated,
            stage="TEST_PROCESS_FAILURE_RETURN",
            conditions=(("sparse_async", 3600),),
            log_handle=runner._LockedWriter(io.StringIO()),
        )
    failure = captured.value
    assert failure.original_type == "PhysicalInvalidity"
    assert failure.original_message == "stub process physics"
    assert failure.physical is True
    assert states[0].budget["search_count"] == 7


def test_truth_is_requested_once_from_an_independent_post_search_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = runner._validate_contract(config)
    state = runner.ReferenceState(validated["development_references"][0])
    state.reference_observations = np.zeros((40, 3), dtype=np.float64)
    conditions = runner._condition_order(config)
    state.rows = [
        {
            "information_design": design,
            "issue_time_seconds": issue_time,
        }
        for design, issue_time in conditions
    ]
    seen_caches: list[dict] = []

    def fake_truth(
        _: dict,
        mechanism: str,
        profile: dict,
        *,
        cache: dict,
        budget: dict,
        cache_stats: dict,
        request_kind: str,
    ) -> dict:
        assert request_kind == "REFERENCE"
        assert mechanism == state.definition["truth_mechanism"]
        assert profile == state.definition["profile"]
        assert cache == {}
        seen_caches.append(cache)
        budget["reference_request_count"] += 1
        budget["ltm_run_count"] += 1
        cache_stats.update({"requests": 1, "hits": 0, "misses": 1})
        record = {
            "observations": np.zeros((40, 3), dtype=np.float64),
            "physical": {"hard_violation_count": 0},
        }
        cache[(mechanism, 0.0, 0.0, 0.0)] = record
        return record

    monkeypatch.setattr(runner.BASE, "_cached_ltm", fake_truth)
    runner._add_truth_diagnostics(
        config,
        validated,
        state,
        stage="TEST_TRUTH_ONLY",
        conditions=conditions,
    )
    assert len(seen_caches) == 1
    assert state.budget["reference_request_count"] == 1
    assert len(state.truth_diagnostics) == 4
    assert state.cache_summaries[-1] == {
        "stage": "TEST_TRUTH_ONLY",
        "requests": 1,
        "hits": 0,
        "misses": 1,
        "unique_ltm_trajectory_count": 1,
    }
    with pytest.raises(ValueError, match="already requested"):
        runner._add_truth_diagnostics(
            config,
            validated,
            state,
            stage="TEST_TRUTH_REPEAT",
            conditions=conditions,
        )


def test_budget_accepts_cache_deduplication_and_rejects_solver_drift() -> None:
    expected = _config()["execution_budget"]["development_sparse_terminal_screen"]
    budget = runner._empty_budget()
    budget.update(
        {
            "ctm_run_count": expected["ctm_run_count"],
            "ctm_solver_steps": expected["ctm_solver_steps"],
            "ctm_cell_updates": expected["ctm_cell_updates"],
            "search_count": expected["search_count"],
            "global_candidate_request_count": expected["search_ltm_request_count"],
            "reference_request_count": expected["post_search_truth_ltm_request_count"],
            "global_exact_objective_evaluation_count": expected[
                "search_exact_objective_evaluation_count"
            ],
            "search_available_component_comparison_count": expected[
                "search_available_component_comparison_count"
            ],
            "post_search_truth_residual_evaluation_count": expected[
                "post_search_truth_residual_evaluation_count"
            ],
            "post_search_truth_component_comparison_count": expected[
                "post_search_truth_component_comparison_count"
            ],
        }
    )
    requests = budget["global_candidate_request_count"] + budget["reference_request_count"]
    misses = requests - 17
    budget.update(
        {
            "ltm_run_count": misses,
            "total_run_count": misses + budget["ctm_run_count"],
            "ltm_solver_steps": misses * 3600,
            "ltm_link_steps": misses * 3600 * 5,
            "total_solver_steps": misses * 3600 + budget["ctm_solver_steps"],
        }
    )
    cache = {
        "requests": requests,
        "hits": 17,
        "misses": misses,
        "stage_scoped_unique_ltm_trajectory_count": misses,
    }
    runner._assert_budget(expected, budget, cache)
    drifted = copy.deepcopy(budget)
    drifted["ltm_solver_steps"] += 1
    with pytest.raises(ValueError, match="internally inconsistent"):
        runner._assert_budget(expected, drifted, cache)


def test_physical_failure_classification_is_reused() -> None:
    assert runner.QUAL._is_physical_failure(runner.PhysicalInvalidity("bad physics"))
    assert not runner.QUAL._is_physical_failure(RuntimeError("technical"))
