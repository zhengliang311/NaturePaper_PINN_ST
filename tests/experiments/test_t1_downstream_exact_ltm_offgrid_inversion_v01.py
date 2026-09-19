from __future__ import annotations

import importlib.util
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
    / "t1_downstream_exact_ltm_offgrid_inversion_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_exact_ltm_offgrid_inversion_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_exact_ltm_offgrid_v01", RUNNER_PATH)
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
    monkeypatch.setattr(runner, "_execute_ctm", forbidden)
    monkeypatch.setattr(runner.DOWNSTREAM_RUNNER, "_run_ltm_candidate", forbidden)
    monkeypatch.setattr(runner.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden)


def _physical() -> dict:
    return {
        "hard_violation_count": 0,
        "nonfinite_value_count": 0,
        "maximum_absolute_ledger_error_vehicles": 0.0,
        "maximum_relative_ledger_error": 0.0,
    }


def _ltm_budget() -> dict:
    return {
        "solver_steps": 3600,
        "link_steps": 18000,
        "sending_and_receiving_evaluations": 36000,
        "internal_node_steps": 7200,
        "external_boundary_steps": 14400,
    }


def _proposal(profile: dict, residual: float) -> dict:
    return {"profile": profile, "exact_residual": residual}


def test_halton_sequence_is_deterministic_unique_and_truth_blind() -> None:
    config = _config()
    context = runner._validate_contract(config)
    first = runner._halton_profiles(config)
    second = runner._halton_profiles(config)
    truths = {
        runner._profile_coordinates(row)
        for row in config["off_grid_truth_profiles"]
    }
    candidates = {
        runner._profile_coordinates(row["profile"])
        for row in first
    }

    assert first == second
    assert len(first) == len(candidates) == 256
    assert candidates.isdisjoint(truths)
    assert len(context["references"]) == 8
    assert context["source_column_indices"] == (0, 1, 2)
    assert all(
        0.0 < coordinate < 1.0
        for row in first
        for coordinate in row["normalized"]
    )


def test_exact_budget_is_frozen_and_counts_both_stages() -> None:
    config = _config()
    derived = runner._derived_budget(config)

    assert config["execution_budget"] == derived
    assert derived["stage_a"]["search_count"] == 128
    assert derived["stage_a"][
        "maximum_pattern_neighbor_ltm_requests_without_deduplication"
    ] == 9_216
    assert derived["maximum"]["maximum_ltm_run_count"] == 18_952
    assert derived["maximum"]["reference_ctm_run_count"] == 8
    assert derived["maximum"]["maximum_total_run_count"] == 18_960
    assert derived["maximum"]["maximum_total_solver_steps"] == 68_256_000
    assert derived["maximum"]["maximum_ltm_link_steps"] == 341_136_000
    assert derived["maximum"]["maximum_ctm_cell_updates"] == 2_880_000
    assert derived["maximum"]["maximum_exact_objective_evaluations"] == 83_968


def test_exact_search_uses_ltm_path_and_retains_separated_competitor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    profiles = runner._halton_profiles(config)
    target = (0.431, 0.477, 0.613)

    def observations(profile: dict) -> np.ndarray:
        normalized = runner._normalize_profile(config, profile)
        values = np.asarray(normalized, dtype=np.float64)
        return np.tile(values, (40, 1))

    bank = [
        {
            "sequence_index": row["sequence_index"],
            "normalized": row["normalized"],
            "profile": row["profile"],
            "observations": observations(row["profile"]),
        }
        for row in profiles
    ]
    calls: list[tuple[float, float, float]] = []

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
        assert request_kind == "PATTERN"
        coordinates = runner._profile_coordinates(profile)
        calls.append(coordinates)
        budget["pattern_neighbor_request_count"] += 1
        cache_stats["requests"] += 1
        cache_stats["misses"] += 1
        return {"observations": observations(profile)}

    monkeypatch.setattr(runner, "_cached_ltm", fake_cached)
    reference = np.tile(np.asarray(target, dtype=np.float64), (40, 1))
    available = np.ones((40, 3), dtype=bool)
    budget = runner._empty_realized_budget()
    result = runner._exact_search(
        {"config": config},
        runner.MECHANISM_SUPPLY,
        bank,
        reference,
        available,
        cache={},
        budget=budget,
        cache_stats={"requests": 0, "hits": 0, "misses": 0},
    )

    assert result["objective_source"] == "EXACT_LTM"
    assert result["global_candidate_count"] == 256
    assert result["normalized_linf_separation"] >= 0.2
    assert 0 < len(calls) <= 72
    assert budget["search_count"] == 1
    assert budget["global_exact_objective_evaluation_count"] == 256
    assert budget["pattern_neighbor_request_count"] == len(calls)
    assert budget["pattern_exact_objective_evaluation_count"] == len(calls)
    assert result["primary"]["exact_residual"] <= min(
        runner._residual(row["observations"], reference, available) for row in bank
    )


def test_1500_competitor_uses_severity_but_not_future_recovery_parameters() -> None:
    config = _config()
    truth = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 1875,
        "recovery_duration_seconds": 375,
    }
    future_wrong = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 2400,
        "recovery_duration_seconds": 900,
    }
    severity_wrong = {
        **future_wrong,
        "plateau_supply_fraction_descriptor": 0.35,
    }
    reference = {"truth_mechanism": runner.MECHANISM_SUPPLY, "profile": truth}
    wrong_mechanism = {
        "primary": _proposal(future_wrong, 1.0),
        "competitor": _proposal(future_wrong, 1.1),
    }
    accepted = {
        runner.MECHANISM_SUPPLY: {
            "primary": _proposal(future_wrong, 0.1),
            "competitor": _proposal(future_wrong, 0.1),
        },
        runner.MECHANISM_DEMAND: wrong_mechanism,
    }
    rejected = {
        runner.MECHANISM_SUPPLY: {
            "primary": _proposal(future_wrong, 0.1),
            "competitor": _proposal(severity_wrong, 0.1),
        },
        runner.MECHANISM_DEMAND: wrong_mechanism,
    }

    assert runner._issue_failures(config, reference, 1500, accepted) == set()
    assert runner._issue_failures(config, reference, 1500, rejected) == {
        "UNRESOLVED_COMPETITOR"
    }


def test_completed_invalid_ltm_and_ctm_runs_are_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    observations = np.zeros((40, 3), dtype=np.float64)
    invalid = {**_physical(), "hard_violation_count": 1}
    ltm_budget = runner._empty_realized_budget()
    monkeypatch.setattr(
        runner,
        "_execute_ltm",
        lambda *_args, **_kwargs: (observations, invalid, _ltm_budget()),
    )
    with pytest.raises(runner.PhysicalInvalidity):
        runner._cached_ltm(
            context,
            runner.MECHANISM_SUPPLY,
            context["references"][0]["profile"],
            cache={},
            budget=ltm_budget,
            cache_stats={"requests": 0, "hits": 0, "misses": 0},
            request_kind="PATTERN",
        )
    assert ltm_budget["ltm_run_count"] == 1
    assert ltm_budget["ltm_solver_steps"] == 3600
    assert ltm_budget["pattern_neighbor_request_count"] == 1

    ctm_budget = runner._empty_realized_budget()
    invalid_ctm = {
        **invalid,
        "method": "GODUNOV_CTM",
        "cell_width_m": 25.0,
        "budget": {"solver_steps": 3600, "ctm_cell_updates": 360_000},
    }
    monkeypatch.setattr(
        runner,
        "_execute_ctm",
        lambda *_args, **_kwargs: (observations, invalid_ctm),
    )
    with pytest.raises(runner.PhysicalInvalidity):
        runner._ctm_references(context, ctm_budget)
    assert ctm_budget["ctm_run_count"] == 1
    assert ctm_budget["ctm_solver_steps"] == 3600
    assert ctm_budget["ctm_cell_updates"] == 360_000


def test_no_trilinear_scientific_path_is_present() -> None:
    config = _config()
    source = RUNNER_PATH.read_text(encoding="utf-8")

    assert "_interpolate" not in source
    assert "_build_tensor" not in source
    assert config["exact_search"]["trilinear_tensor_is_executed"] is False
    assert config["exact_search"]["objective_source"].endswith("LTM_ONLY")


def test_server_guard_precedes_validation_and_output_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_exact_ltm_server_guard_output_must_not_exist"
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
            server_execution_ack=config["execution_policy"]
            ["required_server_acknowledgement"],
        )
    assert not output.exists()


def test_stage_a_failure_is_fail_closed_before_any_ctm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    calls = {"stage_b": 0}
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        runner,
        "_design_screen",
        lambda *_: {"passed": True, "traffic_evolution_call_count": 0},
    )

    def failed_stage_a(*_: object, **__: object) -> tuple[dict, dict]:
        return (
            {
                "stage": "STAGE_A",
                "status": "STAGE_A_CORRECT_MECHANISM_ENVELOPE_MISS",
                "passed": False,
                "failure_reasons": ["CORRECT_MECHANISM_ENVELOPE_MISS"],
            },
            {},
        )

    def forbidden_stage_b(*_: object, **__: object) -> object:
        calls["stage_b"] += 1
        raise AssertionError("Stage B must not run after a Stage A failure")

    monkeypatch.setattr(runner, "_run_stage_a", failed_stage_a)
    monkeypatch.setattr(runner, "_run_stage_b", forbidden_stage_b)
    output = ROOT / ".t1_exact_ltm_stage_a_failure_stub_output"
    assert not output.exists()
    try:
        result = runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"]
            ["required_server_acknowledgement"],
        )
        assert result["status"] == "STAGE_A_CORRECT_MECHANISM_ENVELOPE_MISS"
        assert result["stage_b_executed"] is False
        assert calls["stage_b"] == 0
        assert result["realized_budget"]["ctm_run_count"] == 0
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)
