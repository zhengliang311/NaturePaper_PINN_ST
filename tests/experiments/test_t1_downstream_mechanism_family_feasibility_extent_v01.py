from __future__ import annotations

import copy
import importlib.util
import inspect
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "t1_downstream_mechanism_family_feasibility_extent_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_mechanism_family_feasibility_extent_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_feasibility_extent_v01", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused local tests must not execute traffic evolution")

    monkeypatch.setattr(runner, "_execute_ltm", forbidden)
    monkeypatch.setattr(runner.DOWNSTREAM_RUNNER, "_run_ltm_candidate", forbidden)
    monkeypatch.setattr(runner.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden)
    monkeypatch.setattr(runner.PARENT_RUNNER, "_run_ltm_candidate", forbidden)
    monkeypatch.setattr(runner.PARENT_RUNNER, "_run_ctm_reference", forbidden)


def test_shifted_halton_is_unique_deterministic_and_truth_blind() -> None:
    config = _config()
    context = runner._validate_contract(config)
    first = runner._shifted_halton_profiles(config)
    second = runner._shifted_halton_profiles(config)
    changed_truths = copy.deepcopy(config)
    changed_truths["development_truth_profiles"][0][
        "plateau_supply_fraction_descriptor"
    ] = 0.199
    third = runner._shifted_halton_profiles(changed_truths)
    truth_profiles = [
        *config["development_truth_profiles"],
        *runner._holdout_profiles(config),
    ]
    truths = {runner._profile_coordinates(row) for row in truth_profiles}
    candidates = {
        runner._profile_coordinates(row["profile"])
        for row in first
    }

    assert first == second == third
    assert len(first) == len(candidates) == 4096
    assert candidates.isdisjoint(truths)
    assert len(context["development_references"]) == 8
    assert len(context["holdout_references"]) == 16
    assert tuple(first[0]["normalized"]) == pytest.approx(
        (
            (0.5 + math.sqrt(2.0) - 1.0) % 1.0,
            (1.0 / 3.0 + math.sqrt(3.0) - 1.0) % 1.0,
            (0.2 + math.sqrt(5.0) - 2.0) % 1.0,
        )
    )
    assert "truth" not in inspect.signature(
        runner._shifted_halton_profiles
    ).parameters


def test_latin_hypercube_holdout_matches_frozen_formula_and_bounds() -> None:
    config = _config()
    profiles = runner._holdout_profiles(config)
    normalized = [runner._normalize_profile(config, row) for row in profiles]

    assert [row["profile_id"] for row in profiles] == [
        f"HO{i:02d}" for i in range(1, 9)
    ]
    expected = [
        (
            (i + 0.5) / 8.0,
            ((3 * i) % 8 + 0.5) / 8.0,
            ((5 * i) % 8 + 0.5) / 8.0,
        )
        for i in range(8)
    ]
    assert np.asarray(normalized) == pytest.approx(np.asarray(expected))
    latin_levels = np.asarray([(i + 0.5) / 8.0 for i in range(8)])
    assert np.sort(np.asarray(normalized)[:, 0]) == pytest.approx(latin_levels)
    assert np.sort(np.asarray(normalized)[:, 1]) == pytest.approx(latin_levels)
    assert np.sort(np.asarray(normalized)[:, 2]) == pytest.approx(latin_levels)


def test_frozen_budget_matches_all_reviewed_maxima() -> None:
    config = _config()
    derived = runner._derived_budget(config)
    maximum = derived["maximum"]

    assert config["execution_budget"] == derived
    assert maximum["same_generator_reference_ltm_run_count"] == 24
    assert maximum["row_count"] == 96
    assert maximum["search_count"] == 192
    assert maximum["global_candidate_ltm_run_count"] == 8192
    assert maximum["global_exact_objective_evaluations"] == 786_432
    assert maximum[
        "maximum_local_exact_objective_evaluations"
    ] == 27_648
    assert maximum[
        "maximum_boundary_exact_objective_evaluations"
    ] == 55_296
    assert maximum["maximum_ltm_run_count"] == 91_160
    assert maximum["maximum_total_solver_steps"] == 328_176_000
    assert maximum["maximum_ltm_link_steps"] == 1_640_880_000
    assert maximum["maximum_exact_objective_evaluations"] == 869_376


def test_four_start_search_retains_local_and_boundary_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    normalized_rows = [
        (0.10, 0.10, 0.10),
        (0.20, 0.80, 0.20),
        (0.35, 0.35, 0.90),
        (0.50, 0.50, 0.50),
        (0.65, 0.20, 0.70),
        (0.75, 0.75, 0.25),
        (0.90, 0.40, 0.60),
        (0.95, 0.95, 0.95),
    ]

    def observations(profile: dict) -> np.ndarray:
        return np.asarray([runner._normalize_profile(config, profile)], dtype=float)

    bank = [
        {
            "sequence_index": index + 1,
            "normalized": values,
            "profile": runner._profile_from_normalized(config, values),
            "observations": np.asarray([values], dtype=float),
        }
        for index, values in enumerate(normalized_rows)
    ]

    def fake_cached(
        _context: dict,
        _mechanism: str,
        profile: dict,
        *,
        cache: dict,
        budget: dict,
        cache_stats: dict,
        request_kind: str,
    ) -> dict:
        counter = {
            "LOCAL": "local_neighbor_request_count",
            "BOUNDARY": "boundary_neighbor_request_count",
        }[request_kind]
        budget[counter] += 1
        cache_stats["requests"] += 1
        cache_stats["misses"] += 1
        return {"observations": observations(profile)}

    monkeypatch.setattr(runner, "_cached_ltm", fake_cached)
    budget = runner._empty_realized_budget()
    target = np.asarray([[0.5, 0.5, 0.5]], dtype=float)
    result = runner._mechanism_feasibility_search(
        {"config": config},
        runner.MECHANISM_SUPPLY,
        bank,
        target,
        np.ones((1, 3), dtype=bool),
        1500,
        cache={},
        budget=budget,
        cache_stats={"requests": 0, "hits": 0, "misses": 0},
    )

    assert len(result["start_sequence_indices"]) == 4
    assert result["local_endpoint_count"] == 4
    assert result["finite_feasible_set_nonempty"] is True
    assert result["feasible_anchor_count"] == 2
    assert result["boundary_route_count"] == 4
    assert set(result["parameter_extents_lower_bound"]) == {
        "plateau_supply_fraction_descriptor"
    }
    assert budget["global_exact_objective_evaluation_count"] == len(bank)
    assert 0 < budget["local_exact_objective_evaluation_count"] <= 4 * 6 * 6
    assert 0 < budget["boundary_exact_objective_evaluation_count"] <= 4 * 6 * 6
    assert result["evaluated_objective_count"] == (
        len(bank)
        + budget["local_exact_objective_evaluation_count"]
        + budget["boundary_exact_objective_evaluation_count"]
    )


def test_row_statuses_distinguish_all_four_reachable_cases() -> None:
    config = _config()

    def result(nonempty: bool) -> dict:
        return {"finite_feasible_set_nonempty": nonempty}

    truth = runner.MECHANISM_SUPPLY
    empty = {
        runner.MECHANISM_SUPPLY: result(False),
        runner.MECHANISM_DEMAND: result(False),
    }
    both = {
        runner.MECHANISM_SUPPLY: result(True),
        runner.MECHANISM_DEMAND: result(True),
    }
    correct = {
        runner.MECHANISM_SUPPLY: result(True),
        runner.MECHANISM_DEMAND: result(False),
    }
    wrong = {
        runner.MECHANISM_SUPPLY: result(False),
        runner.MECHANISM_DEMAND: result(True),
    }

    assert runner._classify_mechanism_sets(config, truth, empty)[0] == "SEARCH_FAILURE"
    assert runner._classify_mechanism_sets(config, truth, both)[0] == "MECHANISM_AMBIGUITY"
    assert (
        runner._classify_mechanism_sets(config, truth, correct)[0]
        == "FINITE_MECHANISM_SEPARATED"
    )
    assert (
        runner._classify_mechanism_sets(config, truth, wrong)[0]
        == "MECHANISM_MISCLASSIFICATION"
    )


def test_truth_fields_are_read_only_after_both_mechanism_searches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"searches": 0, "diagnosis": 0}

    class GuardedReference(dict):
        def __getitem__(self, key: str) -> object:
            if key in {"truth_mechanism", "profile"} and calls["searches"] < 2:
                raise AssertionError("truth was read before both searches completed")
            return super().__getitem__(key)

    reference = GuardedReference(
        reference_id="guarded",
        observations=np.zeros((1, 1)),
        truth_mechanism=runner.MECHANISM_SUPPLY,
        profile={name: value for name, value in zip(runner.PARAMETERS, (0.2, 1900, 400))},
    )

    def fake_search(*_: object, **__: object) -> dict:
        calls["searches"] += 1
        return {"finite_feasible_set_nonempty": False}

    def fake_diagnosis(*_: object, **__: object) -> dict:
        assert calls["searches"] == 2
        calls["diagnosis"] += 1
        return {"status": "SEARCH_FAILURE"}

    monkeypatch.setattr(runner, "_available_mask", lambda *_: np.ones((1, 1), bool))
    monkeypatch.setattr(runner, "_mechanism_feasibility_search", fake_search)
    monkeypatch.setattr(runner, "_diagnose_information_row", fake_diagnosis)
    result = runner._evaluate_information_row(
        {"config": _config()},
        reference,
        "sparse_async",
        1500,
        {mechanism: [] for mechanism in runner.MECHANISMS},
        cache={},
        budget=runner._empty_realized_budget(),
        cache_stats={"requests": 0, "hits": 0, "misses": 0},
    )

    assert result["status"] == "SEARCH_FAILURE"
    assert calls == {"searches": 2, "diagnosis": 1}


def test_development_failure_blocks_holdout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_feasibility_extent_dev_gate_stub_output"
    assert not output.exists()
    context = {
        "config": config,
        "holdout_profiles": runner._holdout_profiles(config),
        "development_references": [{}] * 8,
        "holdout_references": [{}] * 16,
    }
    calls: list[int] = []

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_validate_contract", lambda *_: context)
    monkeypatch.setattr(
        runner,
        "_build_global_bank",
        lambda *_args, **_kwargs: {mechanism: [] for mechanism in runner.MECHANISMS},
    )

    def failed_development(
        _context: dict, definitions: list, *_args: object, **_kwargs: object
    ) -> dict:
        calls.append(len(definitions))
        if len(calls) > 1:
            raise AssertionError("holdout ran after development failure")
        return {
            "row_count": 32,
            "all_rows_finite_mechanism_separated": False,
            "status_counts": {"MECHANISM_AMBIGUITY": 1, "FINITE_MECHANISM_SEPARATED": 31},
            "rows": [],
        }

    monkeypatch.setattr(runner, "_run_cohort", failed_development)
    try:
        result = runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"][
                "required_server_acknowledgement"
            ],
        )
        assert result["status"] == "DEVELOPMENT_GATE_FAILED_HOLDOUT_NOT_RUN"
        assert result["holdout_executed"] is False
        assert calls == [8]
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)


def test_server_guard_precedes_validation_output_and_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_feasibility_extent_server_guard_output_must_not_exist"
    assert not output.exists()

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("work was reached before the server guard")

    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    monkeypatch.setattr(runner, "_validate_contract", forbidden)
    with pytest.raises(RuntimeError, match="declared server OS"):
        runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"][
                "required_server_acknowledgement"
            ],
        )
    assert not output.exists()


def test_runner_has_no_ctm_execution_path() -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")

    assert "def _execute_ctm" not in source
    assert "_run_ctm_reference(" not in source
    assert _config()["execution_policy"]["ctm_execution_allowed"] is False
