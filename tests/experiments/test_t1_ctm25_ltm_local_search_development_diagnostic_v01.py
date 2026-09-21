from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs/physics/t1_ctm25_ltm_local_search_development_diagnostic_v0.1.json"
RUNNER_PATH = ROOT / "scripts/experiments/run_t1_ctm25_ltm_local_search_development_diagnostic_v01.py"
SPEC = importlib.util.spec_from_file_location("t1_local_search_development_diagnostic", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("zero-evolution tests must not simulate traffic")

    monkeypatch.setattr(runner.BASE, "_execute_ltm", forbidden)
    monkeypatch.setattr(runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden)


def test_contract_selects_only_five_consumed_rows_and_exact_maximum_budget() -> None:
    config = _config()
    prepared = runner._validate_contract(config)
    assert list(prepared["profiles"]) == ["XG03", "XG04", "XG05", "XG07", "XG08"]
    assert set(prepared["starts"]) == set(prepared["profiles"])
    assert config["reuse_contract"]["start_residual_consistency_absolute_tolerance_vehicles"] == 1e-8
    assert int(np.count_nonzero(prepared["mask"])) == 120
    assert config["execution_budget_maximum"] == runner._expected_budget() == {
        "ctm_run_count": 5, "ltm_run_count": 185, "total_run_count": 190,
        "ctm_solver_steps": 18000, "ltm_solver_steps": 666000,
        "total_solver_steps": 684000, "ctm_cell_updates": 1800000,
        "ltm_link_steps": 3330000, "seed_ltm_request_count": 5,
        "axis_neighbor_ltm_request_count": 180,
        "exact_residual_evaluation_count": 185,
    }
    assert set(prepared["search_context"]) == {
        "config", "parent_config", "base_config", "source_column_indices"
    }
    assert "prospective_profiles" not in prepared["search_context"]["config"]
    assert "development_truth_profiles" not in prepared["search_context"]["config"]


def test_truth_coordinates_and_post_search_diagnostics_do_not_select_starts() -> None:
    baseline = json.loads((ROOT / _config()["reuse_contract"]["baseline_summary_path"]).read_text(encoding="utf-8"))
    original = runner._baseline_starts(baseline)
    mutated = copy.deepcopy(baseline)
    for row in mutated["rows"]:
        row["truth_profile"] = {"decoy": -999.0}
        row["post_search_exact_ltm_truth_residual_vehicles"] = 1e99
    assert runner._baseline_starts(mutated) == original


def test_future_observations_do_not_change_earlier_local_search_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepared = runner._validate_contract(_config())
    context = prepared["search_context"]
    available = np.zeros((40, 3), dtype=bool)
    available[:5, :] = True
    early = np.zeros((40, 3))
    altered_future = early.copy()
    altered_future[5:, :] = 10000.0
    start = {"normalized": (0.5, 0.5, 0.5), "baseline_residual": 0.66}
    calls: list[tuple[float, float, float]] = []

    def fake_evaluate(
        _: dict, __: str, normalized: tuple[float, float, float],
        reference: np.ndarray, mask: np.ndarray, *, cache: dict,
        budget: dict, cache_stats: dict, request_kind: str,
    ) -> dict:
        assert request_kind == "LOCAL"
        calls.append(normalized)
        candidate = np.full((40, 3), 0.6 + sum(abs(value - target) for value, target in zip(normalized, (0.47, 0.49, 0.48))))
        budget["local_neighbor_request_count"] += 1
        budget["local_exact_objective_evaluation_count"] += 1
        return {
            "normalized": normalized,
            "profile": runner.BASE._profile_from_normalized(context["config"], normalized),
            "exact_residual": runner.BASE._residual(candidate, reference, mask),
        }

    monkeypatch.setattr(runner.BASE, "_evaluate_normalized_point", fake_evaluate)
    results = []
    paths = []
    for observations in (early, altered_future):
        calls.clear()
        budget = runner._new_budget()
        result = runner._search_one(context, observations, available, start, 1e-8,
                                    {}, budget, {"requests": 0, "hits": 0, "misses": 0})
        results.append(result)
        paths.append(list(calls))
        assert result["axis_neighbor_evaluation_count"] == 36
        assert len(result["evaluated_neighbors"]) == 36
        assert [tuple(row["normalized"]) for row in result["evaluated_neighbors"]] == calls[1:]
        assert result["all_evaluated_points_minimum_residual_vehicles"] == min(
            result["recomputed_start_residual_vehicles"],
            *(row["exact_residual_vehicles"] for row in result["evaluated_neighbors"]),
        )
        assert runner._budget_view(budget)["exact_residual_evaluation_count"] == 37
    assert paths[0] == paths[1]
    assert results[0] == results[1]


def test_start_residual_mismatch_is_technical_not_a_search_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())["search_context"]
    monkeypatch.setattr(runner.BASE, "_evaluate_normalized_point", lambda *_, **__: {
        "normalized": (0.5, 0.5, 0.5), "profile": {}, "exact_residual": 9.0
    })
    with pytest.raises(ValueError, match="recomputed start residual"):
        runner._search_one(context, np.zeros((40, 3)), np.ones((40, 3), dtype=bool),
                           {"normalized": (0.5, 0.5, 0.5), "baseline_residual": 0.6},
                           1e-8, {}, runner._new_budget(),
                           {"requests": 0, "hits": 0, "misses": 0})


def test_stubbed_complete_run_counts_all_requests_and_keeps_original_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    config = _config()
    prepared = runner._validate_contract(config)
    starts = {
        profile_id: (
            runner.BASE._profile_from_normalized(
                prepared["search_context"]["config"], start["normalized"]
            ),
            start["baseline_residual"],
        )
        for profile_id, start in prepared["starts"].items()
    }
    calls = {"ctm": 0, "ltm": 0}
    monkeypatch.setattr(runner, "_require_server_execution", lambda *_: None)

    def fake_ctm(*_: object) -> tuple[np.ndarray, dict]:
        calls["ctm"] += 1
        return np.zeros((40, 3)), {
            "method": "GODUNOV_CTM", "cell_width_m": 25.0,
            "hard_violation_count": 0, "maximum_relative_ledger_error": 0.0,
            "budget": {"solver_steps": 3600, "ctm_cell_updates": 360000},
        }

    def fake_ltm(_: dict, candidate: dict) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        value = 0.2
        for profile, baseline_residual in starts.values():
            if all(abs(float(candidate[key]) - float(profile[key])) < 1e-9 for key in profile):
                value = baseline_residual
                break
        return np.full((40, 3), value), {
            "hard_violation_count": 0, "nonfinite_value_count": 0,
            "maximum_relative_ledger_error": 0.0,
        }, {
            "solver_steps": 3600, "link_steps": 18000,
            "sending_and_receiving_evaluations": 36000,
            "internal_node_steps": 7200, "external_boundary_steps": 14400,
        }

    monkeypatch.setattr(runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", fake_ctm)
    monkeypatch.setattr(runner.BASE, "_execute_ltm", fake_ltm)
    output = tmp_path / "stubbed-success"
    result = runner.run_experiment(
        config, output_dir=output, source_commit="stubbed",
        server_execution_ack=config["execution_policy"]["required_server_acknowledgement"],
    )
    assert result["status"] == "DEVELOPMENT_DIAGNOSTIC_COMPLETED"
    assert calls == {"ctm": 5, "ltm": 185}
    assert result["realized_budget"] == config["execution_budget_maximum"]
    assert result["baseline_qualification_status_unchanged"] == "CROSS_GENERATOR_SET_VALUED_SEQUENTIAL_NOT_QUALIFIED"
    assert all(row["locally_feasible"] for row in result["rows"])
    assert all(row["axis_neighbor_evaluation_count"] == 36 for row in result["rows"])
    assert all(len(row["evaluated_neighbors"]) == row["axis_neighbor_evaluation_count"] for row in result["rows"])
    assert all(
        len(neighbor["normalized"]) == 3 and np.isfinite(neighbor["exact_residual_vehicles"])
        for row in result["rows"] for neighbor in row["evaluated_neighbors"]
    )
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}


@pytest.mark.parametrize("error,status", [
    (runner.PhysicalInvalidity("invalid CTM trajectory"), "PHYSICAL_INVALIDITY"),
    (RuntimeError("unexpected simulator failure"), "TECHNICAL_INVALIDITY"),
])
def test_evolution_failure_is_logged_and_classified_without_running_traffic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: Exception, status: str,
) -> None:
    config = _config()
    monkeypatch.setattr(runner, "_require_server_execution", lambda *_: None)

    def fake_ctm(*_: object) -> object:
        raise error

    monkeypatch.setattr(runner, "_ctm_observations", fake_ctm)
    output = tmp_path / status
    result = runner.run_experiment(config, output_dir=output, source_commit="stubbed",
                                   server_execution_ack=config["execution_policy"]["required_server_acknowledgement"])
    assert result["status"] == status
    assert result["error"]["message"] == str(error)
    events = [json.loads(line)["event"] for line in (output / "run.log").read_text(encoding="utf-8").splitlines()]
    assert events == ["RUN_STARTED", "PROFILE_STARTED", "CTM_STARTED", "PROFILE_FAILED", "RUN_FAILED", "RUN_FINISHED"]
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}


def test_local_traffic_is_blocked_before_output_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    output = tmp_path / "blocked"
    with pytest.raises(RuntimeError, match="server OS"):
        runner.run_experiment(_config(), output_dir=output, source_commit="stubbed",
                              server_execution_ack=_config()["execution_policy"]["required_server_acknowledgement"])
    assert not output.exists()
