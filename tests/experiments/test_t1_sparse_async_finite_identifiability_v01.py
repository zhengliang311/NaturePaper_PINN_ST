from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT / "configs" / "physics" / "t1_sparse_async_finite_identifiability_v0.1.json"
)
RUNNER_PATH = (
    ROOT / "scripts" / "experiments" / "run_t1_sparse_async_finite_identifiability_v01.py"
)
SPEC = importlib.util.spec_from_file_location("t1_sparse_async_identifiability", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_contract_fixes_candidate_library_information_design_and_true_budget() -> None:
    config = _config()
    candidates, truth_index = runner._validate_contract(config)

    assert len(candidates) == 27
    assert candidates[truth_index] == {
        "candidate_id": "R25_START2100_DURATION0600",
        "plateau_supply_fraction_of_capacity": 0.25,
        "recovery_start_seconds": 2100,
        "recovery_duration_seconds": 600,
    }
    assert config["issue_times_seconds"] == [1500, 2100, 2700, 3600]
    assert config["observation_operator"]["sensor_order"] == list(runner.SENSOR_ORDER)
    assert config["compatibility"]["absolute_tolerance_vehicles"] == 0.5
    assert config["information_designs"]["sparse_async"] == {
        "mechanism": "mcar",
        "empirical_missingness_mechanism_claimed": False,
        "observed_fraction": 0.2,
        "seed": 20260920,
        "delay_steps": [0, 1, 2],
        "delay_step_seconds": 60,
        "expected_observed_slot_count": 40,
        "expected_observed_slot_count_by_sensor": [8, 9, 10, 5, 8],
        "expected_available_slot_count_by_issue_time": {
            "1500": 5,
            "2100": 15,
            "2700": 24,
            "3600": 39,
        },
    }
    assert config["execution_budget"] == {
        "candidate_run_count": 27,
        "solver_steps_per_run": 3600,
        "total_solver_steps": 97200,
        "link_count": 5,
        "total_link_steps": 486000,
        "sending_and_receiving_evaluations": 972000,
        "internal_node_count": 2,
        "total_internal_node_steps": 194400,
        "external_boundary_count": 4,
        "total_external_boundary_steps": 388800,
        "generated_minute_candidate_cells": 5400,
        "full_information_candidate_cell_checks": 11475,
        "sparse_async_candidate_cell_checks": 2241,
        "total_candidate_cell_checks": 13716,
        "traffic_random_seed_count": 0,
        "mask_seed_count": 1,
    }
    assert config["claim_boundary"]["development_only"] is True
    assert (
        "continuous_parameter_identifiability"
        in config["claim_boundary"]["does_not_establish"]
    )
    assert "PINN_performance_or_necessity" in config["claim_boundary"]["does_not_establish"]


def test_runner_loads_only_the_standalone_independent_ltm_file() -> None:
    assert runner.INDEPENDENT_LTM_PATH == (
        ROOT / "src" / "cascade_pinn" / "reference" / "independent_merge_diverge_ltm.py"
    )
    assert runner.run_empty_merge_diverge_ltm.__module__ == (
        "_t1_independent_merge_diverge_ltm"
    )


def test_server_guard_precedes_any_forward_traffic_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    output = ROOT / ".t1_ident_guard_output_must_not_exist"
    assert not output.exists()

    def forbidden_forward_call(**_: object) -> object:
        raise AssertionError("forward traffic solver was reached before the server guard")

    monkeypatch.setattr(runner, "run_empty_merge_diverge_ltm", forbidden_forward_call)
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


def test_primary_supply_profile_uses_exact_interval_mean() -> None:
    config = _config()
    candidate = config["finite_candidate_space"]["true_parameter"]
    common = {
        "candidate": candidate,
        "event_onset_seconds": 1200.0,
        "recovered_fraction": 1.0,
        "interval_seconds": 1.0,
    }

    assert runner.primary_supply_interval_mean(
        **common, interval_start_seconds=1199.0
    ) == 1.0
    assert runner.primary_supply_interval_mean(
        **common, interval_start_seconds=1200.0
    ) == 0.25
    assert runner.primary_supply_interval_mean(
        **common, interval_start_seconds=2099.0
    ) == 0.25
    assert np.isclose(
        runner.primary_supply_interval_mean(
            **common, interval_start_seconds=2100.0
        ),
        0.250625,
        rtol=0.0,
        atol=1e-15,
    )
    assert np.isclose(
        runner.primary_supply_interval_mean(
            **common, interval_start_seconds=2699.0
        ),
        0.999375,
        rtol=0.0,
        atol=1e-15,
    )
    assert runner.primary_supply_interval_mean(
        **common, interval_start_seconds=2700.0
    ) == 1.0


def test_minute_aggregation_preserves_five_channel_vehicle_counts() -> None:
    first_minute = np.tile(np.arange(1.0, 6.0), (60, 1))
    second_minute = np.tile(np.arange(6.0, 11.0), (60, 1))
    observed = runner.aggregate_step_masses(
        np.vstack((first_minute, second_minute)), 60
    )

    assert observed.shape == (2, 5)
    assert observed[0].tolist() == [60.0, 120.0, 180.0, 240.0, 300.0]
    assert observed[1].tolist() == [360.0, 420.0, 480.0, 540.0, 600.0]


def test_fixed_sparse_mask_cardinality_sensor_counts_and_available_clocks() -> None:
    config = _config()
    mask = runner.build_sparse_mask(config)
    observed = mask.observed_array()
    delays = mask.delay_array()

    assert observed.shape == (40, 5)
    assert int(observed.sum()) == 40
    assert observed.sum(axis=0).tolist() == [8, 9, 10, 5, 8]
    expected = {1500: 5, 2100: 15, 2700: 24, 3600: 39}
    previous = np.zeros_like(observed)
    for issue_time in config["issue_times_seconds"]:
        issue_index = config["issue_step_indices_relative_to_first_measurement_end"][
            str(issue_time)
        ]
        available = mask.available_by(issue_index)
        assert int(available.sum()) == expected[issue_time]
        assert np.all(previous <= available)
        for time_index, sensor_index in np.argwhere(available):
            assert time_index + delays[time_index, sensor_index] <= issue_index
        previous = available


def test_finite_compatible_set_keeps_future_recovery_profiles_and_then_contracts() -> None:
    config = _config()
    candidates = runner.candidate_table(config)
    truth_index = runner.true_candidate_index(config, candidates)
    values = np.empty((len(candidates), 2, 1), dtype=np.float64)
    for index, candidate in enumerate(candidates):
        values[index, 0, 0] = 10.0 * float(
            candidate["plateau_supply_fraction_of_capacity"]
        )
        values[index, 1, 0] = float(index)

    early = runner.compatible_candidate_indices(
        values,
        truth_index=truth_index,
        available=np.asarray([[True], [False]]),
        tolerance_vehicles=0.5,
    )
    later = runner.compatible_candidate_indices(
        values,
        truth_index=truth_index,
        available=np.asarray([[True], [True]]),
        tolerance_vehicles=0.5,
    )
    projections = runner._parameter_projections(early, candidates)

    assert truth_index in early
    assert len(early) == 9
    assert projections == {
        "plateau_supply_fraction_of_capacity": [0.25],
        "recovery_start_seconds": [1800, 2100, 2400],
        "recovery_duration_seconds": [300, 600, 900],
    }
    assert later == [truth_index]
    assert set(later).issubset(early)


def test_compatible_set_uses_componentwise_half_vehicle_envelope() -> None:
    values = np.asarray(
        [
            [[1.49, 2.5]],
            [[1.0, 2.0]],
            [[0.49, 1.49]],
            [[1.51, 2.0]],
        ],
        dtype=np.float64,
    )
    compatible = runner.compatible_candidate_indices(
        values,
        truth_index=1,
        available=np.asarray([[True, True]]),
        tolerance_vehicles=0.5,
    )
    assert compatible == [0, 1]
