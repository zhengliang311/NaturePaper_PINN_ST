from __future__ import annotations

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
    / "t1_ctm25_ltm_cross_generator_finite_identifiability_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_ctm25_ltm_cross_generator_identifiability_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_ctm25_ltm_cross_generator", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_physical_runner_bypasses_the_unused_reference_package_initializer() -> None:
    source = inspect.getsource(runner.PHYSICAL_RUNNER)
    assert "from cascade_pinn.reference" not in source
    assert (
        runner.PHYSICAL_RUNNER.run_empty_merge_diverge_ltm
        is runner.PHYSICAL_RUNNER._INDEPENDENT_LTM.run_empty_merge_diverge_ltm
    )


def test_contract_reuses_prior_library_mask_clock_tolerance_and_true_budget() -> None:
    config = _config()
    candidates, target_index, _, mask = runner._validate_contract(config)

    assert len(candidates) == 27
    assert candidates[target_index] == {
        "candidate_id": "R25_START2100_DURATION0600",
        "plateau_supply_fraction_of_capacity": 0.25,
        "recovery_start_seconds": 2100,
        "recovery_duration_seconds": 600,
    }
    assert config["generators"]["reference_observations"] == {
        "solver": "godunov_ctm",
        "cell_width_m": 25.0,
        "run_count": 1,
        "parameter_source": "finite_candidate_space.on_grid_target_parameter",
    }
    assert config["generators"]["candidate_observations"]["run_count"] == 27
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
    assert config["execution_budget"] == runner._expected_budget(config, 27)


def test_server_guard_precedes_both_generators_and_output_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_cross_generator_guard_output_must_not_exist"
    assert not output.exists()

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("traffic generator was reached before the server guard")

    monkeypatch.setattr(runner, "_run_ctm_reference", forbidden)
    monkeypatch.setattr(runner, "_run_ltm_candidate", forbidden)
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

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(RuntimeError, match="acknowledgement"):
        runner.run_experiment(
            config,
            output_dir=output,
            source_commit="test",
            server_execution_ack="WRONG",
        )
    assert not output.exists()


def test_compatibility_requires_external_reference_and_never_accepts_truth_index() -> None:
    parameters = inspect.signature(
        runner.compatible_candidate_indices_against_reference
    ).parameters
    assert "reference_observations" in parameters
    assert "truth_index" not in parameters

    candidates = np.asarray([[[0.0]], [[1.0]], [[2.0]]], dtype=np.float64)
    reference = np.asarray([[1.8]], dtype=np.float64)
    compatible = runner.compatible_candidate_indices_against_reference(
        candidates,
        reference_observations=reference,
        available=np.asarray([[True]]),
        tolerance_vehicles=0.25,
    )
    assert compatible == [2]


def test_future_reference_cells_cannot_affect_an_earlier_information_set() -> None:
    candidates = np.asarray(
        [
            [[1.0], [1000.0]],
            [[1.2], [-1000.0]],
        ],
        dtype=np.float64,
    )
    reference = np.asarray([[1.0], [0.0]], dtype=np.float64)
    early = runner.compatible_candidate_indices_against_reference(
        candidates,
        reference_observations=reference,
        available=np.asarray([[True], [False]]),
        tolerance_vehicles=0.5,
    )
    later = runner.compatible_candidate_indices_against_reference(
        candidates,
        reference_observations=reference,
        available=np.asarray([[True], [True]]),
        tolerance_vehicles=0.5,
    )
    assert early == [0, 1]
    assert later == []


def test_ctm_cumulative_samples_map_to_exact_five_channel_minute_counts() -> None:
    config = _config()
    times = np.arange(0.0, 3600.0 + 10.0, 10.0)
    samples = {
        "time_seconds": times,
        "cumulative_PRIMARY_sink_discharge_vehicles": times,
        "cumulative_BYPASS_sink_discharge_vehicles": 2.0 * times,
        "cumulative_diverge_PRIMARY_vehicles": 3.0 * times,
        "cumulative_merge_SOURCE_A_vehicles": 1.5 * times,
        "cumulative_merge_SOURCE_B_vehicles": 2.5 * times,
        "cumulative_SOURCE_A_admission_vehicles": 2.0 * times,
        "cumulative_SOURCE_B_admission_vehicles": 3.0 * times,
    }
    observed = runner._ctm_samples_to_minute_observations(samples, config)

    assert observed.shape == (40, 5)
    assert np.all(
        observed
        == np.asarray([60.0, 120.0, 180.0, 240.0, 300.0])[None, :]
    )


def test_information_rows_use_external_reference_and_preserve_fixed_check_budget() -> None:
    config = _config()
    candidates, target_index, _, mask = runner._validate_contract(config)
    reference = np.zeros((40, 5), dtype=np.float64)
    candidate_values = np.ones((27, 40, 5), dtype=np.float64)
    candidate_values[target_index] = reference

    sparse, sparse_checks = runner._information_set_rows(
        config,
        candidates,
        candidate_values,
        reference,
        mask,
        design="sparse_async",
        on_grid_target_index=target_index,
    )
    full, full_checks = runner._information_set_rows(
        config,
        candidates,
        candidate_values,
        reference,
        mask,
        design="full_zero_delay_reference",
        on_grid_target_index=target_index,
    )

    assert [row["compatible_candidate_indices"] for row in sparse] == [
        [target_index]
    ] * 4
    assert [row["compatible_candidate_indices"] for row in full] == [
        [target_index]
    ] * 4
    assert sparse_checks == 2241
    assert full_checks == 11475
    assert all(
        row["minimax_explanatory_diagnostic"]["does_not_change_classification"]
        for row in sparse + full
    )


def test_final_classification_is_mutually_exclusive_and_ignores_minimax() -> None:
    target = 13

    def rows(final: list[int]) -> list[dict]:
        return [
            {
                "compatible_candidate_indices": final,
                "minimax_explanatory_diagnostic": {"candidate_ids": ["irrelevant"]},
            }
        ]

    cases = [
        ([], [target], "CROSS_GENERATOR_FULL_REFERENCE_EMPTY"),
        ([2], [2, target], "CROSS_GENERATOR_FULL_REFERENCE_PARAMETER_COMPENSATION"),
        (
            [target, 14],
            [target, 14],
            "CROSS_GENERATOR_FULL_REFERENCE_TARGET_NONUNIQUE",
        ),
        (
            [target],
            [target, 14],
            "CROSS_GENERATOR_FULL_TARGET_SINGLETON_SPARSE_NONUNIQUE",
        ),
        ([target], [target], "CROSS_GENERATOR_SPARSE_TARGET_SINGLETON"),
    ]
    observed = {
        runner._classify_final_sets(
            rows(full), rows(sparse), on_grid_target_index=target
        )
        for full, sparse, _ in cases
    }
    assert observed == {expected for _, _, expected in cases}


def test_stubbed_orchestration_runs_one_ctm_and_twenty_seven_ltm_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    counts = {"ctm": 0, "ltm": 0}

    def fake_ctm(_: dict, __: dict) -> tuple[np.ndarray, dict]:
        counts["ctm"] += 1
        return np.zeros((40, 5), dtype=np.float64), {
            "method": "GODUNOV_CTM",
            "arm_id": "EVENT_RECOVERY",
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

    def fake_ltm(_: dict, __: dict, candidate: dict) -> tuple[np.ndarray, dict, dict]:
        counts["ltm"] += 1
        value = (
            0.0
            if candidate["candidate_id"] == "R25_START2100_DURATION0600"
            else 1.0
        )
        return (
            np.full((40, 5), value, dtype=np.float64),
            {
                "hard_violation_count": 0,
                "nonfinite_value_count": 0,
                "maximum_absolute_ledger_error_vehicles": 0.0,
                "maximum_relative_ledger_error": 0.0,
            },
            {
                "solver_steps": 3600,
                "link_steps": 18000,
                "sending_and_receiving_evaluations": 36000,
                "internal_node_steps": 7200,
                "external_boundary_steps": 14400,
            },
        )

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_run_ctm_reference", fake_ctm)
    monkeypatch.setattr(runner, "_run_ltm_candidate", fake_ltm)
    output = ROOT / ".t1_cross_generator_stub_output"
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

        assert counts == {"ctm": 1, "ltm": 27}
        assert result["status"] == "CROSS_GENERATOR_SPARSE_TARGET_SINGLETON"
        assert result["reference_generator"]["external_to_candidate_tensor"] is True
        assert sorted(path.name for path in output.iterdir()) == [
            "run-summary.json",
            "run.log",
        ]
    finally:
        if output.exists():
            shutil.rmtree(output)
