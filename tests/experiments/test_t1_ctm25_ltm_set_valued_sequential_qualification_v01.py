from __future__ import annotations

import copy
import importlib.util
import inspect
import json
import shutil
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "t1_ctm25_ltm_set_valued_sequential_qualification_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_ctm25_ltm_set_valued_sequential_qualification_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_crossgen_set_v01", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused local tests must not execute traffic evolution")

    monkeypatch.setattr(runner.BASE, "_execute_ltm", forbidden)
    monkeypatch.setattr(
        runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden
    )


def _mechanism_result(indices: set[int]) -> dict:
    return {
        "finite_feasible_set_nonempty": bool(indices),
        "_finite_sequence_indices": set(indices),
    }


def _invariant_rows() -> list[dict]:
    rows: list[dict] = []
    sets = {
        ("sparse_async", 1500): ({1, 2, 3}, {7, 8}),
        ("sparse_async", 3600): ({1, 2}, {7}),
        ("full_zero_delay_reference", 1500): ({1, 2}, {7}),
        ("full_zero_delay_reference", 3600): ({1}, set()),
    }
    for (design, issue), (supply, demand) in sets.items():
        rows.append(
            {
                "reference_id": "R1",
                "information_design": design,
                "issue_time_seconds": issue,
                "mechanism_searches": {
                    runner.MECHANISMS[0]: _mechanism_result(supply),
                    runner.MECHANISMS[1]: _mechanism_result(demand),
                },
            }
        )
    return rows


def _complete_artifacts(context: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    references = copy.deepcopy(context["references"])
    reference_ids = [row["reference_id"] for row in references]
    issue_times = context["public_config"]["reuse_contract"]["issue_times_seconds"]
    rows = [
        {
            "reference_id": reference_id,
            "information_design": design,
            "issue_time_seconds": issue_time,
            "status": "FINITE_MECHANISM_SEPARATED",
            "post_search_exact_ltm_truth_residual_vehicles": 0.4,
        }
        for reference_id in reference_ids
        for design in runner.DESIGNS
        for issue_time in issue_times
    ]
    invariants = [
        {
            "reference_id": reference_id,
            "mechanism": mechanism,
            "relation": "LATER_SUBSET_OF_EARLIER",
            "information_design": design,
            "holds": True,
        }
        for reference_id in reference_ids
        for mechanism in runner.MECHANISMS
        for design in runner.DESIGNS
    ] + [
        {
            "reference_id": reference_id,
            "mechanism": mechanism,
            "relation": "FULL_SUBSET_OF_SPARSE",
            "issue_time_seconds": issue_time,
            "holds": True,
        }
        for reference_id in reference_ids
        for mechanism in runner.MECHANISMS
        for issue_time in issue_times
    ]
    diagnostics = [
        {
            "reference_id": reference_id,
            "truth_was_not_available_to_candidate_generation_or_search": True,
            "maximum_exact_ltm_truth_residual_vehicles_across_rows": 0.4,
        }
        for reference_id in reference_ids
    ]
    return references, rows, invariants, diagnostics


def _fill_completed_budget(config: dict, budget: dict) -> None:
    expected = config["execution_budget"]
    keys = {
        "ltm_run_count": "maximum_ltm_run_count",
        "ctm_run_count": "maximum_ctm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "ctm_solver_steps": "maximum_ctm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "ctm_cell_updates": "maximum_ctm_cell_updates",
        "global_candidate_request_count": "global_candidate_ltm_request_count",
        "reference_request_count": "post_search_truth_ltm_request_count",
        "local_neighbor_request_count": "maximum_local_neighbor_ltm_requests_without_deduplication",
        "boundary_neighbor_request_count": "boundary_neighbor_ltm_request_count",
        "search_count": "search_count",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "local_exact_objective_evaluation_count": "maximum_local_exact_objective_evaluations",
        "boundary_exact_objective_evaluation_count": "boundary_exact_objective_evaluations",
        "post_search_truth_residual_evaluation_count": "post_search_truth_residual_evaluations",
    }
    for realized, frozen in keys.items():
        budget[realized] = int(expected[frozen])


def test_contract_freezes_disjoint_profiles_fixed_bank_and_exact_budget() -> None:
    config = _config()
    context = runner._validate_contract(config)
    normalized = np.asarray(
        [row["normalized_coordinates"] for row in config["prospective_profiles"]]
    )

    assert len(context["references"]) == 16
    assert len(context["global_profiles"]) == 4096
    for axis in range(3):
        assert sorted(np.floor(8.0 * normalized[:, axis]).astype(int)) == list(
            range(8)
        )
    assert all(
        float(row[key]).is_integer()
        for row in config["prospective_profiles"]
        for key in ("recovery_start_seconds", "recovery_duration_seconds")
    )
    prospective = {
        runner.BASE._profile_coordinates(row)
        for row in config["prospective_profiles"]
    }
    old = {
        runner.BASE._profile_coordinates(row)
        for row in [
            *context["config"]["development_truth_profiles"],
            *runner.BASE._holdout_profiles(context["config"]),
        ]
    }
    global_bank = {
        runner.BASE._profile_coordinates(row["profile"])
        for row in context["global_profiles"]
    }
    assert prospective.isdisjoint(old)
    assert prospective.isdisjoint(global_bank)
    assert config["execution_budget"] == runner._expected_budget(config)
    assert config["execution_budget"]["maximum_total_run_count"] == 8_224
    assert config["execution_budget"]["maximum_total_solver_steps"] == 29_606_400
    assert config["execution_budget"]["maximum_exact_search_objective_evaluations"] == 524_288


def test_contract_rejects_ctm_time_coordinates_that_would_be_truncated() -> None:
    config = _config()
    config["prospective_profiles"][0]["recovery_start_seconds"] += 0.5
    config["prospective_profiles"][0]["normalized_coordinates"][1] += 0.5 / 600.0

    with pytest.raises(ValueError, match="not aligned to its time grid"):
        runner._validate_contract(config)


def test_unsupported_python_guard_precedes_validation_output_and_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_crossgen_python_guard_output_must_not_exist"
    assert not output.exists()
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_python_supported", lambda: False)

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("validation was reached before the Python guard")

    monkeypatch.setattr(runner, "_validate_contract", forbidden)
    with pytest.raises(RuntimeError, match="Python >=3.11"):
        runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"][
                "required_server_acknowledgement"
            ],
        )
    assert not output.exists()


def test_fixed_bank_search_uses_one_candidate_universe_and_exact_linf_extent() -> None:
    config = _config()
    context = {"config": {"feasibility_search": {"absolute_tolerance_vehicles": 0.5}}}
    rows = [
        {
            "sequence_index": index + 1,
            "normalized": normalized,
            "profile": {
                parameter: float(normalized[axis])
                for axis, parameter in enumerate(runner.PARAMETERS)
            },
        }
        for index, normalized in enumerate(
            [(0.1, 0.2, 0.3), (0.4, 0.5, 0.6), (0.8, 0.9, 0.7)]
        )
    ]
    bank = {
        "rows": rows,
        "observations": np.asarray([[[0.0]], [[0.4]], [[1.0]]]),
        "normalized": np.asarray([row["normalized"] for row in rows]),
        "sequence_indices": np.asarray([1, 2, 3]),
    }
    budget = runner._empty_realized_budget()
    result = runner._fixed_bank_search(
        context,
        runner.MECHANISMS[0],
        bank,
        np.asarray([[0.0]]),
        np.asarray([[True]]),
        budget,
    )

    assert result["finite_feasible_candidate_count"] == 2
    assert result["_finite_sequence_indices"] == {1, 2}
    assert result["finite_candidate_normalized_linf_diameter"] == pytest.approx(0.3)
    assert result["minimum_residual_candidate"]["sequence_index"] == 1
    assert budget["search_count"] == 1
    assert budget["global_exact_objective_evaluation_count"] == 3
    assert config["search_contract"]["observation_adaptive_local_search_run_count"] == 0


def test_truth_fields_are_read_only_after_each_pair_of_mechanism_searches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"searches": 0, "truth_reads": 0}

    class GuardedReference(dict):
        def __getitem__(self, key: str) -> object:
            if key in {"truth_mechanism", "profile"}:
                if calls["searches"] < 2 or calls["searches"] % 2:
                    raise AssertionError("truth was read before both searches finished")
                calls["truth_reads"] += 1
            return super().__getitem__(key)

    reference = GuardedReference(
        reference_id="R1",
        observations=np.zeros((1, 1)),
        truth_mechanism=runner.MECHANISMS[0],
        profile={parameter: 0.2 for parameter in runner.PARAMETERS},
    )

    def fake_search(*_: object, **__: object) -> dict:
        calls["searches"] += 1
        return _mechanism_result({1})

    monkeypatch.setattr(runner, "_fixed_bank_search", fake_search)
    monkeypatch.setattr(
        runner.BASE, "_available_mask", lambda *_: np.asarray([[True]])
    )
    context = {
        "public_config": {"reuse_contract": {"issue_times_seconds": [1500]}},
        "config": {"row_status": _config()["row_status"]},
    }
    rows = runner._evaluate_rows(
        context,
        [reference],
        {mechanism: {} for mechanism in runner.MECHANISMS},
        runner._empty_realized_budget(),
    )

    assert len(rows) == 2
    assert calls["searches"] == 4
    assert calls["truth_reads"] > 0


def test_fixed_set_invariants_are_checked_and_internal_membership_is_stripped() -> None:
    context = {
        "public_config": {"reuse_contract": {"issue_times_seconds": [1500, 3600]}}
    }
    rows = _invariant_rows()
    checks = runner._check_and_strip_set_invariants(context, rows)

    assert len(checks) == 8
    assert all(check["holds"] for check in checks)
    assert all(
        "_finite_sequence_indices" not in search
        for row in rows
        for search in row["mechanism_searches"].values()
    )

    broken = _invariant_rows()
    broken[1]["mechanism_searches"][runner.MECHANISMS[0]][
        "_finite_sequence_indices"
    ].add(99)
    with pytest.raises(ValueError, match="later finite set"):
        runner._check_and_strip_set_invariants(context, broken)


def test_qualification_outcome_keeps_cooccurring_failure_reasons() -> None:
    config = _config()

    rule = config["qualification_rule"]
    success = runner._qualification_outcome(
        config,
        [
            {
                "status": "FINITE_MECHANISM_SEPARATED",
                "post_search_exact_ltm_truth_residual_vehicles": 0.4,
            }
        ],
    )
    assert success["status"] == rule["success_status"]
    assert success["failure_reasons"] == []

    negative = runner._qualification_outcome(
        config,
        [
            {
                "status": "MECHANISM_AMBIGUITY",
                "post_search_exact_ltm_truth_residual_vehicles": 0.6,
            },
            {
                "status": "SEARCH_FAILURE",
                "post_search_exact_ltm_truth_residual_vehicles": 0.4,
            },
            {
                "status": "FINITE_MECHANISM_SEPARATED",
                "post_search_exact_ltm_truth_residual_vehicles": 0.7,
            },
        ],
    )
    assert negative["status"] == rule["scientific_negative_status"]
    assert negative["failure_reasons"] == [
        "MECHANISM_AMBIGUITY",
        "FIXED_FINITE_SEARCH_INADEQUATE",
        "NOMINAL_TRUTH_CROSS_GENERATOR_INCOMPATIBLE",
        "PARAMETER_COMPENSATION_ONLY",
    ]


def test_completed_matrix_rejects_missing_rows_diagnostics_and_invariants() -> None:
    context = runner._validate_contract(_config())
    references, rows, invariants, diagnostics = _complete_artifacts(context)
    runner._validate_completed_matrix(
        context, references, rows, invariants, diagnostics
    )

    with pytest.raises(ValueError, match="row matrix is incomplete"):
        runner._validate_completed_matrix(
            context, references, rows[:-1], invariants, diagnostics
        )
    with pytest.raises(ValueError, match="truth-diagnostic matrix is incomplete"):
        runner._validate_completed_matrix(
            context, references, rows, invariants, diagnostics[:-1]
        )
    with pytest.raises(ValueError, match="invariant matrix is incomplete"):
        runner._validate_completed_matrix(
            context, references, rows, invariants[:-1], diagnostics
        )


def test_budget_guards_require_exact_completed_counts() -> None:
    config = _config()
    budget = runner._empty_realized_budget()
    runner._assert_budget_within_maximum(config, budget)
    with pytest.raises(ValueError, match="completed realized ltm_run_count"):
        runner._assert_completed_budget(config, budget)

    _fill_completed_budget(config, budget)
    runner._assert_budget_within_maximum(config, budget)
    runner._assert_completed_budget(config, budget)
    budget["ctm_run_count"] = config["execution_budget"]["maximum_ctm_run_count"] + 1
    with pytest.raises(ValueError, match="ctm_run_count"):
        runner._assert_budget_within_maximum(config, budget)


def test_known_ltm_physical_value_errors_are_not_reported_as_technical() -> None:
    assert runner._is_physical_failure(
        ValueError("a candidate LTM run has a hard physical violation")
    )
    assert runner._is_physical_failure(
        ValueError("a candidate LTM run exceeds the mass-ledger tolerance")
    )
    assert not runner._is_physical_failure(ValueError("an unrelated contract error"))


def test_runner_has_no_observation_adaptive_local_or_boundary_search_path() -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")

    assert "BASE._mechanism_feasibility_search(" not in source
    assert "BASE._local_refine_start(" not in source
    assert "BASE._boundary_refine(" not in source
    assert "_fixed_bank_search" in source
    assert "_check_and_strip_set_invariants" in source
    assert "truth" not in inspect.signature(runner._fixed_bank_search).parameters


def test_mocked_run_writes_only_compact_log_and_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_crossgen_mock_output"
    assert not output.exists()
    context = runner._validate_contract(config)
    references, rows, invariants, diagnostics = _complete_artifacts(context)

    def fake_references(_context: dict, budget: dict, _log: object) -> list[dict]:
        _fill_completed_budget(config, budget)
        return references

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_python_supported", lambda: True)
    monkeypatch.setattr(runner, "_validate_contract", lambda *_: context)
    monkeypatch.setattr(runner, "_ctm_references", fake_references)
    monkeypatch.setattr(
        runner.BASE,
        "_build_global_bank",
        lambda *_args, **_kwargs: {mechanism: [] for mechanism in runner.MECHANISMS},
    )
    monkeypatch.setattr(runner, "_bank_arrays", lambda *_: {})
    monkeypatch.setattr(runner, "_evaluate_rows", lambda *_: rows)
    monkeypatch.setattr(
        runner, "_check_and_strip_set_invariants", lambda *_: invariants
    )
    monkeypatch.setattr(
        runner,
        "_add_post_search_truth_diagnostics",
        lambda *_args, **_kwargs: diagnostics,
    )
    try:
        result = runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"][
                "required_server_acknowledgement"
            ],
        )
        assert result["status"] == config["qualification_rule"]["success_status"]
        assert result["failure_reasons"] == []
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)
