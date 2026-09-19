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
    / "t1_supply_demand_mechanism_confusion_v0.2.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_supply_demand_mechanism_confusion_v02.py"
)
SPEC = importlib.util.spec_from_file_location(
    "t1_supply_demand_mechanism_confusion_v02", RUNNER_PATH
)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _passing_analytic() -> dict:
    return {
        "passed": True,
        "traffic_evolution_call_count": 0,
        "flow_equivalence_identity": {"passed": True},
        "local_pre_spillback_rank": {"passed": True},
        "fixed_sparse_support": {"passed": True},
    }


def _candidate_physical() -> dict:
    return {
        "hard_violation_count": 0,
        "nonfinite_value_count": 0,
        "maximum_absolute_ledger_error_vehicles": 0.0,
        "maximum_relative_ledger_error": 0.0,
    }


def _candidate_budget() -> dict:
    return {
        "solver_steps": 3600,
        "link_steps": 18000,
        "sending_and_receiving_evaluations": 36000,
        "internal_node_steps": 7200,
        "external_boundary_steps": 14400,
    }


def _ctm_summary(mechanism: str) -> dict:
    return {
        "method": "GODUNOV_CTM",
        "arm_id": mechanism,
        "maximum_absolute_ledger_error_vehicles": 0.0,
        "maximum_relative_ledger_error": 0.0,
        "hard_violation_count": 0,
        "nonfinite_value_count": 0,
        "source_request_decomposition_residual_max_vehicles": 0.0,
        "node_conservation_residual_max_vehicles": 0.0,
        "full_fifo_turning_ratio_error_max": 0.0,
        "peak_total_internal_storage_vehicles": 1.0,
        "peak_total_internal_storage_time_seconds": 1.0,
        "budget": {"solver_steps": 3600, "ctm_cell_updates": 360000},
        "cell_width_m": 25.0,
        "cells_per_link": [20, 20, 20, 20, 20],
        "cfl": 0.6,
        "elapsed_wall_seconds": 0.0,
    }


def test_contract_freezes_54_candidates_two_targets_mask_clock_and_stage_budgets() -> None:
    config = _config()
    candidates, targets, _, mask = runner._validate_contract(config)

    assert len(candidates) == 54
    assert targets == {
        runner.MECHANISM_SUPPLY: 13,
        runner.MECHANISM_DEMAND: 40,
    }
    assert candidates[13]["candidate_id"] == "SUPPLY_R25_START2100_DURATION0600"
    assert candidates[40]["candidate_id"] == "DEMAND_EQ_R25_START2100_DURATION0600"
    assert candidates[40]["plateau_demand_multiplier"] == pytest.approx(4.0 / 9.0)
    assert config["compatibility"]["absolute_tolerance_vehicles"] == 0.5
    assert config["issue_times_seconds"] == [1500, 2100, 2700, 3600]
    assert int(mask.observed_array().sum()) == 40
    assert mask.observed_array().sum(axis=0).tolist() == [8, 9, 10, 5, 8]
    assert [
        int(
            mask.available_by(
                config["issue_step_indices_relative_to_first_measurement_end"][str(time)]
            ).sum()
        )
        for time in config["issue_times_seconds"]
    ] == [5, 15, 24, 39]
    assert config["execution_budget"]["stage_a"] == runner._expected_budget(
        config, include_stage_b=False
    )
    assert config["execution_budget"]["maximum"] == runner._expected_budget(
        config, include_stage_b=True
    )


def test_exact_demand_interval_mean_handles_an_interior_cap_crossing() -> None:
    config = _config()
    candidates = runner.candidate_table(config)
    profile = candidates[40]
    crossing = 2350.0
    start = crossing - 0.25
    duration = 1.0

    observed = runner.demand_multiplier_interval_mean(
        profile,
        config,
        interval_start_seconds=start,
        interval_seconds=duration,
    )
    multiplier_at_start = (16.0 / 9.0) * runner._supply_factor_at_time(
        profile, config, start
    )
    expected = 0.25 * 0.5 * (multiplier_at_start + 1.0) + 0.75
    supply_throughput = (
        runner._supply_limited_total_throughput_fraction_interval_mean(
            profile,
            config,
            interval_start_seconds=start,
            interval_seconds=duration,
        )
    )

    assert observed == pytest.approx(expected, abs=1e-15)
    assert observed != pytest.approx(multiplier_at_start, abs=1e-6)
    assert 0.75 * observed == pytest.approx(supply_throughput, abs=1e-15)


def test_zero_traffic_analytic_screen_proves_identity_rank_and_sparse_support() -> None:
    config = _config()
    candidates, _, base_config, mask = runner._validate_contract(config)

    result = runner._analytic_screen(config, base_config, candidates, mask)

    assert result["passed"] is True
    assert result["traffic_evolution_call_count"] == 0
    assert result["flow_equivalence_identity"]["profile_count"] == 27
    assert result["flow_equivalence_identity"]["evaluated_interval_count"] == 97200
    assert result["flow_equivalence_identity"][
        "maximum_absolute_error_in_capacity_fraction"
    ] <= 1e-12
    assert result["local_pre_spillback_rank"]["rank"] == 2
    assert result["fixed_sparse_support"]["available_slot_count"] == 5
    assert result["fixed_sparse_support"]["upstream_channel_present"] is True
    assert result["fixed_sparse_support"]["downstream_channel_present"] is True


def test_server_guard_precedes_screen_traffic_and_output_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_mechanism_guard_output_must_not_exist"
    assert not output.exists()

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("work was reached before the server guard")

    monkeypatch.setattr(runner, "_analytic_screen", forbidden)
    monkeypatch.setattr(runner, "_run_ltm_candidate", forbidden)
    monkeypatch.setattr(runner, "_run_ctm_reference", forbidden)
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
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


def test_analytic_failure_stops_before_all_traffic_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    calls = {"ltm": 0, "ctm": 0}

    def failed_screen(*_: object, **__: object) -> dict:
        return {
            "passed": False,
            "traffic_evolution_call_count": 0,
            "flow_equivalence_identity": {"passed": False},
            "local_pre_spillback_rank": {"passed": True},
            "fixed_sparse_support": {"passed": True},
        }

    def forbidden_ltm(*_: object, **__: object) -> object:
        calls["ltm"] += 1
        raise AssertionError("LTM must not run after analytic failure")

    def forbidden_ctm(*_: object, **__: object) -> object:
        calls["ctm"] += 1
        raise AssertionError("CTM must not run after analytic failure")

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_analytic_screen", failed_screen)
    monkeypatch.setattr(runner, "_run_ltm_candidate", forbidden_ltm)
    monkeypatch.setattr(runner, "_run_ctm_reference", forbidden_ctm)
    output = ROOT / ".t1_mechanism_analytic_fail_stub_output"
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

        assert result["status"] == "ANALYTIC_SCREEN_FAILED"
        assert calls == {"ltm": 0, "ctm": 0}
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)


def test_stage_a_structural_failure_runs_54_ltm_and_zero_ctm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    calls = {"ltm": 0, "ctm": 0}

    def fake_ltm(*_: object, **__: object) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        return (
            np.zeros((40, 5), dtype=np.float64),
            _candidate_physical(),
            _candidate_budget(),
        )

    def forbidden_ctm(*_: object, **__: object) -> object:
        calls["ctm"] += 1
        raise AssertionError("CTM must not run after Stage A failure")

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_analytic_screen", lambda *args: _passing_analytic())
    monkeypatch.setattr(runner, "_run_ltm_candidate", fake_ltm)
    monkeypatch.setattr(runner, "_run_ctm_reference", forbidden_ctm)
    output = ROOT / ".t1_mechanism_stage_a_fail_stub_output"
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

        assert result["status"] == "STRUCTURAL_LIBRARY_CONFUSION"
        assert result["stage_b_executed"] is False
        assert calls == {"ltm": 54, "ctm": 0}
        assert result["realized_budget"] == config["execution_budget"]["stage_a"]
    finally:
        if output.exists():
            shutil.rmtree(output)


def test_stubbed_full_orchestration_runs_54_ltm_then_two_external_ctm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    candidates = runner.candidate_table(config)
    index_by_id = {row["candidate_id"]: index for index, row in enumerate(candidates)}
    calls = {"ltm": 0, "ctm": 0}
    sequence: list[str] = []

    def fake_ltm(
        _: dict, __: dict, candidate: dict
    ) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        sequence.append("ltm")
        value = 2.0 * index_by_id[candidate["candidate_id"]]
        return (
            np.full((40, 5), value, dtype=np.float64),
            _candidate_physical(),
            _candidate_budget(),
        )

    def fake_ctm(
        _: dict, __: dict, mechanism: str, profile: dict
    ) -> tuple[np.ndarray, dict]:
        calls["ctm"] += 1
        sequence.append("ctm")
        assert profile["mechanism"] == mechanism
        value = 2.0 * index_by_id[profile["candidate_id"]]
        return np.full((40, 5), value, dtype=np.float64), _ctm_summary(mechanism)

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_analytic_screen", lambda *args: _passing_analytic())
    monkeypatch.setattr(runner, "_run_ltm_candidate", fake_ltm)
    monkeypatch.setattr(runner, "_run_ctm_reference", fake_ctm)
    output = ROOT / ".t1_mechanism_full_stub_output"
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

        assert calls == {"ltm": 54, "ctm": 2}
        assert sequence == ["ltm"] * 54 + ["ctm"] * 2
        assert (
            result["status"]
            == "SPARSE_BIDIRECTIONAL_MECHANISM_AND_PROFILE_SINGLETON"
        )
        assert result["realized_budget"] == config["execution_budget"]["maximum"]
        assert all(
            row["external_to_candidate_tensor"] is True
            for row in result["stage_b_external_ctm_references"].values()
        )
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)


def test_issue_time_excludes_future_full_reference_cells() -> None:
    config = _config()
    candidates, _, _, mask = runner._validate_contract(config)
    values = np.full((54, 40, 5), 10.0, dtype=np.float64)
    values[0] = 0.0
    values[1] = 0.0
    values[1, 5, 0] = 1.0
    reference = np.zeros((40, 5), dtype=np.float64)

    rows, _ = runner._information_set_rows(
        config,
        candidates,
        values,
        reference,
        mask,
        design="full_zero_delay_reference",
        correct_target_index=0,
    )

    assert 1 in rows[0]["compatible_candidate_indices"]
    assert 1 not in rows[1]["compatible_candidate_indices"]


def test_external_classification_is_mutually_exclusive_and_minimax_free() -> None:
    config = _config()
    candidates, targets, _, _ = runner._validate_contract(config)
    supply = targets[runner.MECHANISM_SUPPLY]
    demand = targets[runner.MECHANISM_DEMAND]

    def diagnostic(
        supply_full: list[int],
        demand_full: list[int],
        supply_sparse: list[int],
        demand_sparse: list[int],
    ) -> dict:
        def rows(final: list[int]) -> list[dict]:
            return [
                {
                    "compatible_candidate_indices": final,
                    "minimax_explanatory_diagnostic": {
                        "candidate_ids": ["irrelevant"]
                    },
                }
            ]

        return {
            runner.MECHANISM_SUPPLY: {
                "full_zero_delay_reference": rows(supply_full),
                "sparse_async": rows(supply_sparse),
            },
            runner.MECHANISM_DEMAND: {
                "full_zero_delay_reference": rows(demand_full),
                "sparse_async": rows(demand_sparse),
            },
        }

    cases = [
        (
            diagnostic([], [demand], [supply], [demand]),
            "CROSS_GENERATOR_ENVELOPE_EXHAUSTED",
        ),
        (
            diagnostic([supply, demand], [demand], [supply, demand], [demand]),
            "FULL_INFORMATION_MECHANISM_CONFUSION",
        ),
        (
            diagnostic([supply, supply + 1], [demand], [supply, supply + 1], [demand]),
            "FULL_INFORMATION_PROFILE_PARTIAL",
        ),
        (
            diagnostic([supply], [demand], [supply, demand], [demand]),
            "FULL_BIDIRECTIONAL_SINGLETON_SPARSE_MECHANISM_CONFUSION",
        ),
        (
            diagnostic([supply], [demand], [supply, supply + 1], [demand]),
            "FULL_BIDIRECTIONAL_SINGLETON_SPARSE_PROFILE_PARTIAL",
        ),
        (
            diagnostic([supply], [demand], [supply], [demand]),
            "SPARSE_BIDIRECTIONAL_MECHANISM_AND_PROFILE_SINGLETON",
        ),
    ]
    observed = {
        runner._classify_external_results(candidates, targets, rows)
        for rows, _ in cases
    }
    assert observed == {expected for _, expected in cases}
