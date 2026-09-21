from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT / "configs/physics/t1_complete_search_d4_v8_cross_generator_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts/experiments/run_t1_complete_search_d4_v8_cross_generator_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_complete_d4_v8_v01", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("zero-evolution tests must not simulate traffic")

    monkeypatch.setattr(runner.BASE, "_execute_ltm", forbidden)
    monkeypatch.setattr(
        runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden
    )


def test_contract_freezes_profiles_grid_collisions_and_exact_maximum_budget() -> None:
    config = _config()
    context = runner._validate_contract(config)
    assert context["preflight"] == {
        "new_truth_coordinate_count": 12,
        "new_truth_cache_key_count": 24,
        "global_cache_key_count": 8192,
        "old_truth_coordinate_overlap_count": 0,
        "global_coordinate_overlap_count": 0,
        "old_truth_cache_key_overlap_count": 0,
        "global_cache_key_overlap_count": 0,
        "all_time_coordinates_align_to_1_0p5_0p25_seconds": True,
    }
    assert config["reference_generator"] == {
        "method": "GODUNOV_CTM",
        "cell_width_m": 6.25,
        "time_step_seconds": 0.25,
        "link_count": 5,
        "cells_per_link": 80,
        "cell_count": 400,
        "solver_steps_per_run": 14400,
        "development_reference_count": 8,
        "validation_reference_count": 16,
        "reference_must_be_outside_all_old_truths_and_the_ltm_candidate_bank": True,
    }
    assert config["execution_budget"] == runner._expected_budget()
    assert config["execution_budget"]["maximum"] == {
        "reference_count": 24,
        "row_count": 96,
        "search_count": 192,
        "fixed_set_invariant_check_count": 192,
        "maximum_ctm_run_count": 24,
        "maximum_ltm_run_count": 35096,
        "maximum_total_run_count": 35120,
        "global_candidate_ltm_request_count": 8192,
        "axis_ltm_request_count": 6912,
        "endpoint_neighborhood_ltm_request_count": 19968,
        "post_search_truth_ltm_request_count": 24,
        "global_exact_objective_evaluations": 786432,
        "axis_exact_objective_evaluations": 6912,
        "endpoint_neighborhood_exact_objective_evaluations": 19968,
        "maximum_exact_search_objective_evaluations": 813312,
        "post_search_truth_residual_evaluations": 96,
        "maximum_ltm_solver_steps": 126345600,
        "maximum_ctm_solver_steps": 345600,
        "maximum_total_solver_steps": 126691200,
        "maximum_ltm_link_steps": 631728000,
        "maximum_ctm_cell_updates": 138240000,
        "maximum_assumes_no_cache_deduplication": True,
    }
    assert len(context["development_references"]) == 8
    assert len(context["validation_references"]) == 16


def _fake_adaptive_evaluator(
    context: dict,
    calls: list[tuple[str, tuple[float, float, float]]],
):
    def evaluate(
        _: dict,
        __: str,
        normalized: tuple[float, float, float],
        ___: np.ndarray,
        ____: np.ndarray,
        *,
        cache: dict,
        budget: dict,
        cache_stats: dict,
        request_kind: str,
    ) -> tuple[dict, bool]:
        calls.append((request_kind, normalized))
        request_counter = {
            "LOCAL": "local_neighbor_request_count",
            "BOUNDARY": "boundary_neighbor_request_count",
        }[request_kind]
        objective_counter = {
            "LOCAL": "local_exact_objective_evaluation_count",
            "BOUNDARY": "boundary_exact_objective_evaluation_count",
        }[request_kind]
        budget[request_counter] += 1
        budget[objective_counter] += 1
        cache_stats["requests"] += 1
        cache_stats["hits"] += 1
        return (
            {
                "normalized": normalized,
                "profile": runner.BASE._profile_from_normalized(
                    context["config"], normalized
                ),
                "exact_residual": 1.0,
            },
            True,
        )

    return evaluate


def test_axis_search_keeps_all_six_clipped_direction_requests_at_every_level(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    calls: list[tuple[str, tuple[float, float, float]]] = []
    monkeypatch.setattr(
        runner,
        "_evaluate_adaptive_point",
        _fake_adaptive_evaluator(context, calls),
    )
    start = {
        "sequence_index": 1,
        "normalized": [0.0, 0.0, 0.0],
        "profile": runner.BASE._profile_from_normalized(
            context["config"], (0.0, 0.0, 0.0)
        ),
    }
    budget = runner._empty_budget()
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    endpoint, internal, public = runner._axis_search(
        context,
        runner.MECHANISMS[0],
        start,
        0.0,
        np.zeros((40, 3)),
        np.ones((40, 3), dtype=bool),
        cache={},
        budget=budget,
        cache_stats=cache_stats,
    )
    assert endpoint["normalized"] == (0.0, 0.0, 0.0)
    assert len(calls) == len(internal) == len(public) == 36
    assert budget["local_neighbor_request_count"] == 36
    assert budget["local_exact_objective_evaluation_count"] == 36
    assert cache_stats == {"requests": 36, "hits": 36, "misses": 0}
    assert sum(row["was_clipped"] for row in public) == 18
    assert all(
        len([row for row in public if row["level_index"] == level]) == 6
        for level in range(6)
    )
    assert all(
        row["normalized"] == [0.0, 0.0, 0.0]
        for row in public
        if row["direction"] == -1
    )


def test_endpoint_neighborhood_reflects_to_domain_and_counts_all_104_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    calls: list[tuple[str, tuple[float, float, float]]] = []
    monkeypatch.setattr(
        runner,
        "_evaluate_adaptive_point",
        _fake_adaptive_evaluator(context, calls),
    )
    center = {
        "normalized": (0.005, 0.995, 0.5),
        "exact_residual": 0.0,
    }
    budget = runner._empty_budget()
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    internal, public = runner._endpoint_neighborhood(
        context,
        runner.MECHANISMS[0],
        center,
        np.zeros((40, 3)),
        np.ones((40, 3), dtype=bool),
        cache={},
        budget=budget,
        cache_stats=cache_stats,
    )
    assert len(calls) == len(internal) == len(public) == 104
    assert budget["boundary_neighbor_request_count"] == 104
    assert budget["boundary_exact_objective_evaluation_count"] == 104
    assert cache_stats == {"requests": 104, "hits": 104, "misses": 0}
    assert any(row["was_reflected"] for row in public)
    assert all(
        all(0.0 <= value <= 1.0 for value in row["normalized"])
        for row in public
    )
    assert all(row["fixed_center_normalized"] == [0.005, 0.995, 0.5] for row in public)
    assert [row["direction"] for row in public[:26]] == [
        list(direction) for direction in runner.NEIGHBORHOOD_DIRECTIONS
    ]


def test_one_complete_search_has_exact_4096_plus_36_plus_104_objectives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    mechanism = runner.MECHANISMS[0]
    rows = [
        {
            "sequence_index": item["sequence_index"],
            "normalized": item["normalized"],
            "profile": item["profile"],
            "observations": np.zeros((40, 3)),
        }
        for item in context["global_profiles"]
    ]
    bank = runner.QUAL._bank_arrays({mechanism: rows})[mechanism]
    calls: list[tuple[str, tuple[float, float, float]]] = []
    monkeypatch.setattr(
        runner,
        "_evaluate_adaptive_point",
        _fake_adaptive_evaluator(context, calls),
    )
    budget = runner._empty_budget()
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    result = runner._complete_search(
        context,
        mechanism,
        bank,
        np.zeros((40, 3)),
        np.ones((40, 3), dtype=bool),
        cache={},
        budget=budget,
        cache_stats=cache_stats,
    )
    assert result["planned_objective_evaluation_count"] == 4236
    assert result["fixed_bank"]["global_candidate_count"] == 4096
    assert result["axis_search"]["request_count"] == 36
    assert result["endpoint_neighborhood"]["request_count"] == 104
    assert len(calls) == 140
    assert budget["search_count"] == 1
    assert budget["global_exact_objective_evaluation_count"] == 4096
    assert budget["local_exact_objective_evaluation_count"] == 36
    assert budget["boundary_exact_objective_evaluation_count"] == 104
    assert "_finite_sequence_indices" in result["fixed_bank"]


def _invariant_rows(reference_count: int) -> list[dict]:
    rows: list[dict] = []
    fixed_sets = {
        ("sparse_async", 1500): ({1, 2, 3}, {7, 8}),
        ("sparse_async", 3600): ({1, 2}, {7}),
        ("full_zero_delay_reference", 1500): ({1, 2}, {7}),
        ("full_zero_delay_reference", 3600): ({1}, set()),
    }
    for reference_index in range(reference_count):
        for (design, issue_time), sets in fixed_sets.items():
            rows.append(
                {
                    "reference_id": f"R{reference_index:02d}",
                    "information_design": design,
                    "issue_time_seconds": issue_time,
                    "mechanism_searches": {
                        mechanism: {
                            "fixed_bank": {"_finite_sequence_indices": set(indices)}
                        }
                        for mechanism, indices in zip(runner.MECHANISMS, sets)
                    },
                }
            )
    return rows


@pytest.mark.parametrize(("reference_count", "expected_checks"), [(8, 64), (16, 128)])
def test_fixed_bank_inclusion_is_separate_and_has_exact_stage_count(
    reference_count: int, expected_checks: int,
) -> None:
    rows = _invariant_rows(reference_count)
    checks = runner._check_and_strip_fixed_invariants(
        runner._validate_contract(_config()), rows
    )
    assert len(checks) == expected_checks
    assert all(row["holds"] for row in checks)
    assert all(
        "_finite_sequence_indices"
        not in search["fixed_bank"]
        for row in rows
        for search in row["mechanism_searches"].values()
    )


def test_development_scientific_failure_never_generates_validation_references(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    config = _config()
    order: list[str] = []
    monkeypatch.setattr(runner.QUAL, "_require_server_execution", lambda *_: None)

    def fake_bank(*_: object, **__: object) -> dict:
        order.append("bank")
        return {mechanism: [] for mechanism in runner.MECHANISMS}

    monkeypatch.setattr(runner.BASE, "_build_global_bank", fake_bank)
    monkeypatch.setattr(
        runner.QUAL,
        "_bank_arrays",
        lambda banks: {mechanism: {} for mechanism in runner.MECHANISMS},
    )

    def fake_references(
        context: dict, definitions: list[dict], budget: dict, handle: object,
    ) -> list[dict]:
        cohort = definitions[0]["cohort"]
        order.append(f"ctm:{cohort}")
        if "VALIDATION" in cohort:
            raise AssertionError("validation references must not be generated")
        return [{**row, "observations": np.zeros((40, 3))} for row in definitions]

    monkeypatch.setattr(runner, "_ctm_references", fake_references)

    def fake_rows(*_: object, **__: object) -> list[dict]:
        order.append("search")
        return [
            {
                "reference_id": f"R{index // 4}",
                "information_design": runner.DESIGNS[(index // 2) % 2],
                "issue_time_seconds": (1500, 3600)[index % 2],
                "status": "SEARCH_FAILURE",
            }
            for index in range(32)
        ]

    monkeypatch.setattr(runner, "_evaluate_stage", fake_rows)
    monkeypatch.setattr(
        runner,
        "_check_and_strip_fixed_invariants",
        lambda *_: order.append("invariants") or [{"holds": True}] * 64,
    )

    def fake_truth(
        context: dict, references: list[dict], rows: list[dict], **_: object,
    ) -> list[dict]:
        order.append("truth")
        for row in rows:
            row["post_search_exact_ltm_truth_residual_vehicles"] = 0.0
        return [{"reference_id": row["reference_id"]} for row in references]

    monkeypatch.setattr(runner.QUAL, "_add_post_search_truth_diagnostics", fake_truth)
    monkeypatch.setattr(runner, "_validate_stage_matrix", lambda *_: None)
    monkeypatch.setattr(runner, "_assert_stage_budget", lambda *_, **__: {})
    monkeypatch.setattr(
        runner,
        "_stage_result",
        lambda outcome, *args: {**outcome, "rows": args[1]},
    )
    output = tmp_path / "development-negative"
    result = runner.run_experiment(
        config,
        output_dir=output,
        source_commit="stubbed",
        server_execution_ack=config["execution_policy"]["required_server_acknowledgement"],
    )
    assert result["status"] == "DEVELOPMENT_NOT_QUALIFIED_VALIDATION_NOT_RUN"
    assert result["validation"] == {
        "executed": False,
        "status": "NOT_RUN_DEVELOPMENT_NOT_QUALIFIED",
        "reference_generation_started": False,
        "profiles_remain_unconsumed": True,
    }
    assert order == ["bank", "ctm:COMPLETE_SEARCH_DEVELOPMENT", "search", "invariants", "truth"]
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}


def test_development_pass_automatically_runs_validation_with_the_same_bank(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    config = _config()
    order: list[str] = []
    monkeypatch.setattr(runner.QUAL, "_require_server_execution", lambda *_: None)

    def fake_bank(*_: object, **__: object) -> dict:
        order.append("bank")
        return {mechanism: [] for mechanism in runner.MECHANISMS}

    monkeypatch.setattr(runner.BASE, "_build_global_bank", fake_bank)
    monkeypatch.setattr(
        runner.QUAL,
        "_bank_arrays",
        lambda banks: {mechanism: {} for mechanism in runner.MECHANISMS},
    )

    def fake_references(
        context: dict, definitions: list[dict], budget: dict, handle: object,
    ) -> list[dict]:
        cohort = definitions[0]["cohort"]
        order.append(f"ctm:{cohort}")
        return [{**row, "observations": np.zeros((40, 3))} for row in definitions]

    monkeypatch.setattr(runner, "_ctm_references", fake_references)

    def fake_rows(
        context: dict, references: list[dict], *args: object, **kwargs: object,
    ) -> list[dict]:
        cohort = references[0]["cohort"]
        order.append(f"search:{cohort}")
        rows: list[dict] = []
        for reference in references:
            for design in runner.DESIGNS:
                for issue_time in (1500, 3600):
                    rows.append(
                        {
                            "reference_id": reference["reference_id"],
                            "information_design": design,
                            "issue_time_seconds": issue_time,
                            "status": "FINITE_MECHANISM_SEPARATED",
                        }
                    )
        return rows

    monkeypatch.setattr(runner, "_evaluate_stage", fake_rows)

    def fake_invariants(context: dict, rows: list[dict]) -> list[dict]:
        order.append("invariants")
        return [{"holds": True}] * (len(rows) * 2)

    monkeypatch.setattr(runner, "_check_and_strip_fixed_invariants", fake_invariants)

    def fake_truth(
        context: dict, references: list[dict], rows: list[dict], **_: object,
    ) -> list[dict]:
        order.append("truth")
        for row in rows:
            row["post_search_exact_ltm_truth_residual_vehicles"] = 0.0
        return [{"reference_id": row["reference_id"]} for row in references]

    monkeypatch.setattr(runner.QUAL, "_add_post_search_truth_diagnostics", fake_truth)
    monkeypatch.setattr(runner, "_validate_stage_matrix", lambda *_: None)
    monkeypatch.setattr(runner, "_assert_stage_budget", lambda *_, **__: {})
    monkeypatch.setattr(
        runner,
        "_stage_result",
        lambda outcome, *args: {**outcome, "row_count": len(args[1])},
    )
    output = tmp_path / "both-stages"
    result = runner.run_experiment(
        config,
        output_dir=output,
        source_commit="stubbed",
        server_execution_ack=config["execution_policy"]["required_server_acknowledgement"],
    )
    assert result["status"] == "ONE_SHOT_VALIDATION_QUALIFIED"
    assert result["validation"]["executed"]
    assert result["validation"]["status"] == "ONE_SHOT_VALIDATION_QUALIFIED"
    assert order == [
        "bank",
        "ctm:COMPLETE_SEARCH_DEVELOPMENT",
        "search:COMPLETE_SEARCH_DEVELOPMENT",
        "invariants",
        "truth",
        "ctm:COMPLETE_SEARCH_ONE_SHOT_VALIDATION",
        "search:COMPLETE_SEARCH_ONE_SHOT_VALIDATION",
        "invariants",
        "truth",
    ]
    assert order.count("bank") == 1


def test_local_traffic_is_blocked_before_output_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    output = tmp_path / "blocked"
    with pytest.raises(RuntimeError, match="server OS"):
        runner.run_experiment(
            _config(),
            output_dir=output,
            source_commit="stubbed",
            server_execution_ack=_config()["execution_policy"][
                "required_server_acknowledgement"
            ],
        )
    assert not output.exists()
