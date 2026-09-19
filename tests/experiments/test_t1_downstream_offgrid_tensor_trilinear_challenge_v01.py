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
    / "t1_downstream_offgrid_tensor_trilinear_challenge_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_offgrid_tensor_trilinear_challenge_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_downstream_offgrid_v01", RUNNER_PATH)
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


def _proposal(role: str, profile: dict, residual: float) -> dict:
    return {
        "role": role,
        "profile": profile,
        "exact_maximum_absolute_residual_vehicles": residual,
    }


def test_contract_reuses_exact_mask_and_freezes_eight_references() -> None:
    context = runner._validate_contract(_config())
    source = context["source_mask"]
    downstream = context["sparse_mask"]
    columns = tuple(context["source_column_indices"])

    assert len(context["tensor_candidates"]) == 250
    assert len(context["references"]) == 8
    assert np.array_equal(
        downstream.observed_array(), source.observed_array()[:, columns]
    )
    assert np.array_equal(downstream.delay_array(), source.delay_array()[:, columns])
    assert int(downstream.observed_array().sum()) == 27
    assert downstream.observed_array().sum(axis=0).tolist() == [8, 9, 10]
    tensor_coordinates = {
        runner._profile_coordinates(row) for row in context["tensor_candidates"]
    }
    assert all(
        runner._profile_coordinates(reference["profile"]) not in tensor_coordinates
        for reference in context["references"]
    )


def test_formula_screen_reads_no_traffic_and_preserves_mask() -> None:
    context = runner._validate_contract(_config())
    source_observed = context["source_mask"].observed_array().copy()
    source_delays = context["source_mask"].delay_array().copy()

    result = runner._design_screen(context)

    assert result["passed"] is True
    assert result["traffic_evolution_call_count"] == 0
    assert result["profile_count"] == 129
    assert result["evaluated_interval_count"] == 129 * 3600
    assert np.array_equal(context["source_mask"].observed_array(), source_observed)
    assert np.array_equal(context["source_mask"].delay_array(), source_delays)


def test_budget_counts_four_issue_times_and_assumes_no_deduplication() -> None:
    config = _config()
    derived = runner._derived_budget(config)

    assert config["execution_budget"] == derived
    per_stage_exact = 8 * 2 * 2 * 4 * 2
    assert per_stage_exact == 256
    assert derived["stage_a"][
        "maximum_exact_check_ltm_run_count_without_deduplication"
    ] == per_stage_exact
    assert derived["maximum"]["maximum_ltm_run_count"] == 770
    assert derived["maximum"]["reference_ctm_run_count"] == 8
    assert derived["maximum"]["maximum_total_run_count"] == 778
    assert derived["maximum"]["maximum_total_solver_steps"] == 2_800_800
    assert derived["maximum"]["maximum_assumes_no_exact_check_deduplication"]
    assert derived["maximum"][
        "maximum_interpolated_objective_evaluations"
    ] == 1_048_576


def test_cache_reuses_duplicate_trajectory_but_does_not_change_maximum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    calls = {"ltm": 0}

    def fake_ltm(*_: object, **__: object) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        return np.zeros((40, 3), dtype=np.float64), _physical(), _ltm_budget()

    monkeypatch.setattr(runner, "_execute_ltm", fake_ltm)
    cache: dict = {}
    budget = runner._empty_realized_budget()
    stats = {"requests": 0, "hits": 0, "misses": 0}
    profile = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 1875,
        "recovery_duration_seconds": 375,
    }

    first = runner._cached_ltm(
        context,
        runner.MECHANISM_SUPPLY,
        profile,
        cache=cache,
        budget=budget,
        cache_stats=stats,
        origin="FIRST",
    )
    second = runner._cached_ltm(
        context,
        runner.MECHANISM_SUPPLY,
        profile,
        cache=cache,
        budget=budget,
        cache_stats=stats,
        origin="SECOND",
    )

    assert first is second
    assert calls["ltm"] == 1
    assert stats == {"requests": 2, "hits": 1, "misses": 1}
    assert budget["ltm_run_count"] == 1
    assert context["config"]["execution_budget"]["maximum"][
        "maximum_ltm_run_count"
    ] == 770
    assert first["origins"] == {"FIRST", "SECOND"}


def test_1500_never_requires_future_recovery_parameters() -> None:
    config = _config()
    truth = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 1875,
        "recovery_duration_seconds": 375,
    }
    early_estimate = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 2400,
        "recovery_duration_seconds": 900,
    }
    reference = {
        "truth_mechanism": runner.MECHANISM_SUPPLY,
        "profile": truth,
    }
    mechanism_results = {
        runner.MECHANISM_SUPPLY: {
            "surrogate_exact_disagreement": False,
            "proposals": [
                _proposal("INTERPOLATED_GLOBAL_OPTIMUM", early_estimate, 0.1),
                _proposal("BEST_DISTINCT_CELL_COMPETITOR", early_estimate, 0.8),
            ],
        },
        runner.MECHANISM_DEMAND: {
            "surrogate_exact_disagreement": False,
            "proposals": [
                _proposal("INTERPOLATED_GLOBAL_OPTIMUM", early_estimate, 1.0),
                _proposal("BEST_DISTINCT_CELL_COMPETITOR", early_estimate, 1.1),
            ],
        },
    }

    early_failures = runner._issue_failures(
        config, reference, 1500, mechanism_results
    )
    terminal_failures = runner._issue_failures(
        config, reference, 3600, mechanism_results
    )

    assert early_failures == set()
    assert "TERMINAL_PARAMETER_MISS" in terminal_failures


def test_1500_rejects_compatible_distinct_cell_severity_competitor() -> None:
    config = _config()
    truth = {
        "plateau_supply_fraction_descriptor": 0.175,
        "recovery_start_seconds": 1875,
        "recovery_duration_seconds": 375,
    }
    reference = {
        "truth_mechanism": runner.MECHANISM_SUPPLY,
        "profile": truth,
    }
    correct_primary = dict(truth)
    wrong_severity_competitor = {
        **truth,
        "plateau_supply_fraction_descriptor": 0.35,
    }
    mechanism_results = {
        runner.MECHANISM_SUPPLY: {
            "surrogate_exact_disagreement": False,
            "proposals": [
                _proposal("INTERPOLATED_GLOBAL_OPTIMUM", correct_primary, 0.1),
                _proposal(
                    "BEST_DISTINCT_CELL_COMPETITOR",
                    wrong_severity_competitor,
                    0.1,
                ),
            ],
        },
        runner.MECHANISM_DEMAND: {
            "surrogate_exact_disagreement": False,
            "proposals": [
                _proposal("INTERPOLATED_GLOBAL_OPTIMUM", correct_primary, 1.0),
                _proposal("BEST_DISTINCT_CELL_COMPETITOR", correct_primary, 1.1),
            ],
        },
    }

    failures = runner._issue_failures(config, reference, 1500, mechanism_results)

    assert failures == {"UNRESOLVED_COMPETITOR"}


def test_invalid_completed_ltm_and_ctm_runs_remain_in_realized_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = runner._validate_contract(_config())
    invalid_physical = {**_physical(), "hard_violation_count": 1}
    observations = np.zeros((40, 3), dtype=np.float64)
    ltm_budget = runner._empty_realized_budget()

    monkeypatch.setattr(
        runner,
        "_execute_ltm",
        lambda *_args, **_kwargs: (observations, invalid_physical, _ltm_budget()),
    )
    with pytest.raises(runner.PhysicalInvalidity):
        runner._cached_ltm(
            context,
            runner.MECHANISM_SUPPLY,
            context["references"][0]["profile"],
            cache={},
            budget=ltm_budget,
            cache_stats={"requests": 0, "hits": 0, "misses": 0},
            origin="INVALID_LTM",
        )
    assert ltm_budget["ltm_run_count"] == 1
    assert ltm_budget["total_solver_steps"] == 3600
    assert ltm_budget["ltm_link_steps"] == 18_000

    ctm_budget = runner._empty_realized_budget()
    invalid_ctm = {
        **invalid_physical,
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
    assert ctm_budget["total_solver_steps"] == 3600
    assert ctm_budget["ctm_cell_updates"] == 360_000


def test_interpolation_bank_has_fixed_4096_points_and_distinct_competitor() -> None:
    config = _config()
    tensor = np.zeros((5, 5, 5, 40, 3), dtype=np.float64)
    for i, j, k in np.ndindex((5, 5, 5)):
        tensor[i, j, k, :, :] = float(i + 2 * j + 3 * k)
    bank = runner._build_interpolation_bank(config, tensor)
    reference = np.zeros((40, 3), dtype=np.float64)
    available = np.zeros((40, 3), dtype=bool)
    available[:5, :] = True

    proposals = runner._search_proposals(bank, reference, available)

    assert len(bank["points"]) == 4096
    assert bank["predictions"].shape == (4096, 40, 3)
    assert [proposal["role"] for proposal in proposals] == [
        "INTERPOLATED_GLOBAL_OPTIMUM",
        "BEST_DISTINCT_CELL_COMPETITOR",
    ]
    assert proposals[0]["cell"] != proposals[1]["cell"]
    assert proposals[0]["coordinate_key"] != proposals[1]["coordinate_key"]


def test_server_guard_precedes_validation_and_output_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_offgrid_server_guard_output_must_not_exist"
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
                "status": "STAGE_A_EARLY_MECHANISM_CONFUSION",
                "passed": False,
                "failure_reasons": ["EARLY_MECHANISM_CONFUSION"],
            },
            {},
        )

    def forbidden_stage_b(*_: object, **__: object) -> object:
        calls["stage_b"] += 1
        raise AssertionError("Stage B must not run after any Stage A failure")

    monkeypatch.setattr(runner, "_run_stage_a", failed_stage_a)
    monkeypatch.setattr(runner, "_run_stage_b", forbidden_stage_b)
    output = ROOT / ".t1_offgrid_stage_a_failure_stub_output"
    assert not output.exists()
    try:
        result = runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack=config["execution_policy"][
                "required_server_acknowledgement"
            ],
        )

        assert result["status"] == "STAGE_A_EARLY_MECHANISM_CONFUSION"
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


def test_required_failure_statuses_are_frozen() -> None:
    config = _config()
    assert config["failure_status_precedence"] == [
        "PHYSICAL_INVALIDITY",
        "SURROGATE_EXACT_DISAGREEMENT",
        "CORRECT_MECHANISM_ENVELOPE_MISS",
        "EARLY_MECHANISM_CONFUSION",
        "EARLY_SEVERITY_MISS",
        "UNRESOLVED_COMPETITOR",
        "TERMINAL_PARAMETER_MISS",
    ]
    assert config["technical_failure_status"] == "TECHNICAL_INVALIDITY"
