from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs/physics/t1_xg07_endpoint_neighborhood_development_diagnostic_v0.1.json"
RUNNER_PATH = ROOT / "scripts/experiments/run_t1_xg07_endpoint_neighborhood_development_diagnostic_v01.py"
SPEC = importlib.util.spec_from_file_location("t1_xg07_endpoint_neighborhood", RUNNER_PATH)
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
    monkeypatch.setattr(runner.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden)


def test_contract_uses_consumed_xg07_endpoint_and_exact_104_unique_neighbors() -> None:
    config = _config()
    prepared = runner._validate_contract(config)
    summary = json.loads((ROOT / config["reuse_contract"]["local_search_summary_path"]).read_text(encoding="utf-8"))
    row = next(item for item in summary["rows"] if item["profile_id"] == "XG07")
    center = prepared["center"]["normalized"]
    assert center == tuple(row["endpoint_normalized"])
    assert prepared["center"]["residual"] == row["endpoint_residual_vehicles"]
    assert len(prepared["neighbors"]) == 104
    assert len({tuple(item["normalized"]) for item in prepared["neighbors"]}) == 104
    assert [item["normalized_step"] for item in prepared["neighbors"]] == list(runner.STEPS[0:1]) * 26 + list(runner.STEPS[1:2]) * 26 + list(runner.STEPS[2:3]) * 26 + list(runner.STEPS[3:4]) * 26
    assert [item["direction"] for item in prepared["neighbors"][:26]] == list(runner.DIRECTIONS)
    assert all(item["normalized"] == tuple(center[axis] + item["normalized_step"] * item["direction"][axis] for axis in range(3)) for item in prepared["neighbors"])
    assert config["execution_budget_exact"] == runner._expected_budget() == {
        "ctm_run_count": 1, "ltm_run_count": 105, "total_run_count": 106,
        "ctm_solver_steps": 3600, "ltm_solver_steps": 378000,
        "total_solver_steps": 381600, "ctm_cell_updates": 360000,
        "ltm_link_steps": 1890000, "center_ltm_request_count": 1,
        "neighbor_ltm_request_count": 104, "exact_residual_evaluation_count": 105,
    }
    assert "prospective_profiles" not in prepared["search_context"]["config"]
    assert "development_truth_profiles" not in prepared["search_context"]["config"]


def test_truth_decoys_cannot_move_center() -> None:
    config = _config()
    summary = json.loads((ROOT / config["reuse_contract"]["local_search_summary_path"]).read_text(encoding="utf-8"))
    original = runner._load_center(summary)
    mutated = copy.deepcopy(summary)
    for row in mutated["rows"]:
        row["truth_profile"] = {"decoy": -999.0}
        row["post_search_exact_ltm_truth_residual_vehicles"] = 1e99
    assert runner._load_center(mutated) == original


def test_all_neighbors_evaluated_even_after_first_feasible_point(monkeypatch: pytest.MonkeyPatch) -> None:
    prepared = runner._validate_contract(_config())
    center = prepared["center"]["normalized"]
    calls: list[tuple[float, float, float]] = []

    def fake_evaluate(
        _: dict, __: str, normalized: tuple[float, float, float],
        reference: np.ndarray, mask: np.ndarray, *, cache: dict,
        budget: dict, cache_stats: dict, request_kind: str,
    ) -> dict:
        assert request_kind == "LOCAL"
        assert mask is prepared["mask"]
        calls.append(normalized)
        budget["local_neighbor_request_count"] += 1
        budget["local_exact_objective_evaluation_count"] += 1
        residual = prepared["center"]["residual"] if normalized == center else 0.4 if len(calls) == 2 else 0.8
        return {"normalized": normalized, "profile": {}, "exact_residual": residual}

    monkeypatch.setattr(runner.BASE, "_evaluate_normalized_point", fake_evaluate)
    result = runner._evaluate_neighborhood(
        prepared, np.zeros((40, 3)), {}, runner.QUAL._empty_realized_budget(),
        {"requests": 0, "hits": 0, "misses": 0}, 1e-8,
    )
    assert calls == [center, *(item["normalized"] for item in prepared["neighbors"])]
    assert result["neighbor_evaluation_count"] == 104
    assert result["feasible_neighbor_count"] == 1
    assert result["neighborhood_contains_feasible_point"]
    assert result["best_point"]["normalized"] == list(prepared["neighbors"][0]["normalized"])
    assert result["best_neighbor"]["normalized"] == list(prepared["neighbors"][0]["normalized"])
    assert result["neighbor_minimum_residual_vehicles"] == 0.4
    assert result["all_evaluated_points_minimum_residual_vehicles"] == 0.4


def test_neighbor_minimum_is_not_replaced_by_a_better_consumed_center(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepared = runner._validate_contract(_config())
    center = prepared["center"]["normalized"]

    def fake_evaluate(
        _: dict, __: str, normalized: tuple[float, float, float],
        reference: np.ndarray, mask: np.ndarray, *, cache: dict,
        budget: dict, cache_stats: dict, request_kind: str,
    ) -> dict:
        residual = prepared["center"]["residual"] if normalized == center else 0.9
        return {"normalized": normalized, "profile": {}, "exact_residual": residual}

    monkeypatch.setattr(runner.BASE, "_evaluate_normalized_point", fake_evaluate)
    result = runner._evaluate_neighborhood(
        prepared, np.zeros((40, 3)), {}, runner.QUAL._empty_realized_budget(),
        {"requests": 0, "hits": 0, "misses": 0}, 1e-8,
    )
    assert result["neighbor_minimum_residual_vehicles"] == 0.9
    assert result["best_neighbor"]["normalized"] != list(center)
    assert result["all_evaluated_points_minimum_residual_vehicles"] == prepared["center"]["residual"]
    assert result["feasible_neighbor_count"] == 0
    assert not result["neighborhood_contains_feasible_point"]


def test_center_residual_mismatch_stops_before_neighbor_search(monkeypatch: pytest.MonkeyPatch) -> None:
    prepared = runner._validate_contract(_config())
    calls = 0

    def fake_evaluate(*_: object, **__: object) -> dict:
        nonlocal calls
        calls += 1
        return {"normalized": prepared["center"]["normalized"], "profile": {}, "exact_residual": 9.0}

    monkeypatch.setattr(runner.BASE, "_evaluate_normalized_point", fake_evaluate)
    with pytest.raises(ValueError, match="recomputed XG07 center residual"):
        runner._evaluate_neighborhood(
            prepared, np.zeros((40, 3)), {}, runner.QUAL._empty_realized_budget(),
            {"requests": 0, "hits": 0, "misses": 0}, 1e-8,
        )
    assert calls == 1


def test_stubbed_server_run_has_exact_budget_and_compact_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    config = _config()
    prepared = runner._validate_contract(config)
    center_profile = runner.BASE._profile_from_normalized(
        prepared["search_context"]["config"], prepared["center"]["normalized"]
    )
    calls = {"ctm": 0, "ltm": 0}
    monkeypatch.setattr(runner.LOCAL, "_require_server_execution", lambda *_: None)

    def fake_ctm(*_: object) -> tuple[np.ndarray, dict]:
        calls["ctm"] += 1
        return np.zeros((40, 3)), {
            "method": "GODUNOV_CTM", "cell_width_m": 25.0,
            "hard_violation_count": 0, "maximum_relative_ledger_error": 0.0,
            "budget": {"solver_steps": 3600, "ctm_cell_updates": 360000},
        }

    def fake_ltm(_: dict, candidate: dict) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        is_center = all(abs(float(candidate[key]) - float(value)) < 1e-12 for key, value in center_profile.items())
        value = prepared["center"]["residual"] if is_center else 0.4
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
    output = tmp_path / "stubbed-complete"
    result = runner.run_experiment(
        config, output_dir=output, source_commit="stubbed",
        server_execution_ack=config["execution_policy"]["required_server_acknowledgement"],
    )
    assert result["status"] == "RETROSPECTIVE_NEIGHBORHOOD_DIAGNOSTIC_COMPLETED"
    assert calls == {"ctm": 1, "ltm": 105}
    assert result["realized_budget"] == config["execution_budget_exact"]
    assert result["cache"] == {"requests": 105, "hits": 0, "misses": 105}
    assert len(result["row"]["evaluated_neighbors"]) == 104
    assert result["row"]["feasible_neighbor_count"] == 104
    assert result["original_qualification_status_unchanged"] == "CROSS_GENERATOR_SET_VALUED_SEQUENTIAL_NOT_QUALIFIED"
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}


def test_local_traffic_is_blocked_before_output_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner.LOCAL.platform, "system", lambda: "Windows")
    output = tmp_path / "blocked"
    with pytest.raises(RuntimeError, match="server OS"):
        runner.run_experiment(
            _config(), output_dir=output, source_commit="stubbed",
            server_execution_ack=_config()["execution_policy"]["required_server_acknowledgement"],
        )
    assert not output.exists()
