from __future__ import annotations

import copy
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
    / "t1_downstream_only_upstream_observation_necessity_counterexample_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_only_upstream_observation_necessity_counterexample_v01.py"
)
SPEC = importlib.util.spec_from_file_location(
    "t1_downstream_only_counterexample_v01", RUNNER_PATH
)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused local tests must not execute traffic evolution")

    monkeypatch.setattr(runner.PARENT_RUNNER, "_run_ltm_candidate", forbidden)
    monkeypatch.setattr(runner.PARENT_RUNNER, "_run_ctm_reference", forbidden)


def _passing_design_screen() -> dict:
    return {
        "passed": True,
        "traffic_evolution_call_count": 0,
        "flow_equivalence_identity": {"passed": True},
        "parent_mask_column_slice": {"passed": True},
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


def test_contract_uses_exact_parent_mask_columns_without_resampling() -> None:
    config = _config()
    _, candidates, targets, _, source_mask, downstream_mask = (
        runner._validate_contract(config)
    )
    columns = tuple(config["observation_operator"]["source_column_indices"])

    assert len(candidates) == 54
    assert targets == {
        runner.MECHANISM_SUPPLY: 13,
        runner.MECHANISM_DEMAND: 40,
    }
    assert np.array_equal(
        downstream_mask.observed_array(), source_mask.observed_array()[:, columns]
    )
    assert np.array_equal(
        downstream_mask.delay_array(), source_mask.delay_array()[:, columns]
    )
    assert int(downstream_mask.observed_array().sum()) == 27
    assert downstream_mask.observed_array().sum(axis=0).tolist() == [8, 9, 10]
    assert [
        int(
            downstream_mask.available_by(
                config["issue_step_indices_relative_to_first_measurement_end"][
                    str(issue_time)
                ]
            ).sum()
        )
        for issue_time in config["issue_times_seconds"]
    ] == [2, 11, 18, 26]


def test_source_contract_rejects_seed_drift_before_any_traffic() -> None:
    config = copy.deepcopy(_config())
    config["reuse_contract"]["source_sparse_mask"]["seed"] += 1

    with pytest.raises(ValueError, match="sparse-mask source differs: seed"):
        runner._validate_contract(config)


def test_design_screen_is_formula_only_and_preserves_the_source_mask() -> None:
    config = _config()
    parent, candidates, _, base_config, source_mask, downstream_mask = (
        runner._validate_contract(config)
    )
    source_observed = source_mask.observed_array().copy()
    source_delays = source_mask.delay_array().copy()

    result = runner._design_screen(
        parent, base_config, candidates, source_mask, downstream_mask
    )

    assert result["passed"] is True
    assert result["traffic_evolution_call_count"] == 0
    assert result["flow_equivalence_identity"]["profile_count"] == 27
    assert result["flow_equivalence_identity"]["evaluated_interval_count"] == 97200
    assert result["parent_mask_column_slice"]["passed"] is True
    assert np.array_equal(source_mask.observed_array(), source_observed)
    assert np.array_equal(source_mask.delay_array(), source_delays)


def test_budget_is_derived_for_three_channels_and_never_exceeds_56_runs() -> None:
    config = _config()

    assert config["execution_budget"]["stage_a"] == runner._expected_budget(
        config, include_stage_b=False
    )
    assert config["execution_budget"]["maximum"] == runner._expected_budget(
        config, include_stage_b=True
    )
    assert config["execution_budget"]["stage_a"]["total_run_count"] == 54
    assert config["execution_budget"]["maximum"]["total_run_count"] == 56
    assert (
        config["execution_budget"]["maximum"]["generated_minute_total_cells"]
        == 6720
    )
    assert config["execution_budget"]["maximum"]["traffic_random_seed_count"] == 0


def test_terminal_classification_is_ordered_and_mutually_exclusive() -> None:
    config = _config()
    _, candidates, targets, _, _, _ = runner._validate_contract(config)
    supply = targets[runner.MECHANISM_SUPPLY]
    demand = targets[runner.MECHANISM_DEMAND]

    def diagnostic(supply_final: list[int], demand_final: list[int]) -> dict:
        def rows(final: list[int]) -> list[dict]:
            return [{"compatible_candidate_indices": final}]

        return {
            runner.MECHANISM_SUPPLY: {
                "full_zero_delay_reference": rows(supply_final),
                "sparse_async": rows(supply_final),
            },
            runner.MECHANISM_DEMAND: {
                "full_zero_delay_reference": rows(demand_final),
                "sparse_async": rows(demand_final),
            },
        }

    cases = [
        (
            diagnostic([], [demand]),
            "STAGE_A_FULL_INFORMATION_EMPTY_SET",
        ),
        (
            diagnostic([supply + 1], [demand]),
            "STAGE_A_FULL_INFORMATION_NON_TARGET_SINGLETON",
        ),
        (
            diagnostic([supply + 1, supply + 2], [demand]),
            "STAGE_A_FULL_INFORMATION_TARGET_EXCLUDED",
        ),
        (
            diagnostic([supply, demand], [demand]),
            "STAGE_A_FULL_INFORMATION_MECHANISM_CONFUSION",
        ),
        (
            diagnostic([supply, supply + 1], [demand]),
            "STAGE_A_FULL_INFORMATION_PROFILE_AMBIGUITY",
        ),
        (
            diagnostic([supply], [demand]),
            "STAGE_A_FULL_INFORMATION_TARGET_SINGLETON",
        ),
    ]
    observed = [
        runner._classify_terminal_full_sets(
            candidates, targets, rows, stage_prefix="STAGE_A"
        )
        for rows, _ in cases
    ]

    assert observed == [expected for _, expected in cases]
    assert len(set(observed)) == len(cases)


def test_server_guard_precedes_screen_traffic_and_output_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_downstream_only_guard_output_must_not_exist"
    assert not output.exists()

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("work was reached before the server guard")

    monkeypatch.setattr(runner, "_validate_contract", forbidden)
    monkeypatch.setattr(runner, "_design_screen", forbidden)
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


def test_stage_a_ambiguity_runs_54_ltm_and_zero_ctm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    calls = {"ltm": 0, "ctm": 0}

    def fake_ltm(*_: object, **__: object) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        return (
            np.zeros((40, 3), dtype=np.float64),
            _candidate_physical(),
            _candidate_budget(),
        )

    def forbidden_ctm(*_: object, **__: object) -> object:
        calls["ctm"] += 1
        raise AssertionError("CTM must not run after Stage A ambiguity")

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_design_screen", lambda *args: _passing_design_screen())
    monkeypatch.setattr(runner, "_run_ltm_candidate", fake_ltm)
    monkeypatch.setattr(runner, "_run_ctm_reference", forbidden_ctm)
    output = ROOT / ".t1_downstream_only_stage_a_ambiguity_stub_output"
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

        assert result["status"] == "STAGE_A_FULL_INFORMATION_MECHANISM_CONFUSION"
        assert result["stage_b_executed"] is False
        assert calls == {"ltm": 54, "ctm": 0}
        assert result["realized_budget"] == config["execution_budget"]["stage_a"]
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)


def test_stubbed_full_path_reports_four_sparse_and_full_projections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    _, candidates, _, _, _, _ = runner._validate_contract(config)
    index_by_id = {row["candidate_id"]: index for index, row in enumerate(candidates)}
    calls = {"ltm": 0, "ctm": 0}
    sequence: list[str] = []

    def fake_ltm(
        _: dict, __: dict, candidate: dict, ___: tuple[int, ...]
    ) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        sequence.append("ltm")
        value = 2.0 * index_by_id[candidate["candidate_id"]]
        return (
            np.full((40, 3), value, dtype=np.float64),
            _candidate_physical(),
            _candidate_budget(),
        )

    def fake_ctm(
        _: dict,
        __: dict,
        mechanism: str,
        profile: dict,
        ___: tuple[int, ...],
    ) -> tuple[np.ndarray, dict]:
        calls["ctm"] += 1
        sequence.append("ctm")
        assert profile["mechanism"] == mechanism
        value = 2.0 * index_by_id[profile["candidate_id"]]
        return np.full((40, 3), value, dtype=np.float64), _ctm_summary(mechanism)

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_design_screen", lambda *args: _passing_design_screen())
    monkeypatch.setattr(runner, "_run_ltm_candidate", fake_ltm)
    monkeypatch.setattr(runner, "_run_ctm_reference", fake_ctm)
    output = ROOT / ".t1_downstream_only_full_stub_output"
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

        assert result["status"] == "STAGE_B_FULL_INFORMATION_TARGET_SINGLETON"
        assert calls == {"ltm": 54, "ctm": 2}
        assert sequence == ["ltm"] * 54 + ["ctm"] * 2
        assert result["realized_budget"] == config["execution_budget"]["maximum"]
        for container_name in (
            "stage_a_internal_downstream_information_sets",
            "stage_b_external_downstream_information_sets",
        ):
            container = result[container_name]
            for mechanism in runner.MECHANISMS:
                for design in ("sparse_async", "full_zero_delay_reference"):
                    rows = container[mechanism][design]
                    assert [row["issue_time_seconds"] for row in rows] == [
                        1500,
                        2100,
                        2700,
                        3600,
                    ]
                    assert all(
                        "mechanism" in row["parameter_projections"] for row in rows
                    )
                    assert all(
                        "recovery_start_seconds" in row["parameter_projections"]
                        for row in rows
                    )
    finally:
        if output.exists():
            shutil.rmtree(output)
