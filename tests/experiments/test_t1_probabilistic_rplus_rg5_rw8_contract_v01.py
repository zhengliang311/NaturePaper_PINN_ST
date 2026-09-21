from __future__ import annotations

import json
from numbers import Real
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT / "configs/physics/t1_probabilistic_rplus_rg5_rw8_v0.1.json"
)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _coordinates_from_profile(profile: dict) -> tuple[float, float, float] | None:
    if "normalized_coordinates" in profile:
        values = profile["normalized_coordinates"]
        if isinstance(values, list) and len(values) == 3:
            return tuple(round(float(value), 12) for value in values)
    keys = (
        "plateau_supply_fraction_descriptor",
        "recovery_start_seconds",
        "recovery_duration_seconds",
    )
    if all(key in profile and isinstance(profile[key], Real) for key in keys):
        return (
            round((float(profile[keys[0]]) - 0.15) / 0.20, 12),
            round((float(profile[keys[1]]) - 1800.0) / 600.0, 12),
            round((float(profile[keys[2]]) - 300.0) / 600.0, 12),
        )
    return None


def _walk_profiles(value: object) -> set[tuple[float, float, float]]:
    found: set[tuple[float, float, float]] = set()
    if isinstance(value, dict):
        coordinates = _coordinates_from_profile(value)
        if coordinates is not None:
            found.add(coordinates)
        for child in value.values():
            found.update(_walk_profiles(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_walk_profiles(child))
    return found


def test_profile_formulas_mappings_and_grid_alignment() -> None:
    config = _config()
    parent_path = ROOT / config["physics"]["parent_config_path"]
    parent = json.loads(parent_path.read_text(encoding="utf-8"))
    assert parent["experiment_id"] == config["physics"]["parent_experiment_id"]
    assert config["execution_policy"]["required_server_acknowledgement"] == (
        "ACK_SERVER_ONLY_T1_PROBABILISTIC_RPLUS_RG5_RW8_V01"
    )
    development = config["development_profiles"]
    validation = config["validation_profiles"]
    assert len(development) == 5
    assert len(validation) == 8

    expected_development = [
        (
            (index + 0.35) / 5.0,
            ((2 * index) % 5 + 0.65) / 5.0,
            ((3 * index) % 5 + 0.85) / 5.0,
        )
        for index in range(5)
    ]
    expected_validation = [
        (
            (index + 0.75) / 8.0,
            ((5 * index) % 8 + 0.25) / 8.0,
            ((3 * index) % 8 + 0.50) / 8.0,
        )
        for index in range(8)
    ]
    for profile, expected in zip(
        development + validation, expected_development + expected_validation, strict=True
    ):
        coordinates = tuple(float(value) for value in profile["normalized_coordinates"])
        assert np.allclose(coordinates, expected, rtol=0.0, atol=1e-12)
        assert np.isclose(
            profile["plateau_supply_fraction_descriptor"],
            0.15 + 0.20 * coordinates[0],
        )
        assert np.isclose(
            profile["recovery_start_seconds"], 1800.0 + 600.0 * coordinates[1]
        )
        assert np.isclose(
            profile["recovery_duration_seconds"], 300.0 + 600.0 * coordinates[2]
        )
        for key in ("recovery_start_seconds", "recovery_duration_seconds"):
            assert np.isclose(float(profile[key]) / 0.25, round(float(profile[key]) / 0.25))


def test_new_truths_are_unique_and_disjoint_from_prior_project_coordinates() -> None:
    config = _config()
    new_coordinates = {
        _coordinates_from_profile(profile)
        for profile in config["development_profiles"] + config["validation_profiles"]
    }
    assert None not in new_coordinates
    assert len(new_coordinates) == 13

    old_coordinates: set[tuple[float, float, float]] = set()
    for path in (ROOT / "configs/physics").glob("t1_*.json"):
        if path.resolve() == CONFIG_PATH.resolve():
            continue
        old_coordinates.update(_walk_profiles(json.loads(path.read_text(encoding="utf-8"))))
    assert new_coordinates.isdisjoint(old_coordinates)

    prior = config["common_prior"]
    size = int(prior["ensemble_size_per_mechanism"])
    multipliers = tuple(int(value) for value in prior["rank_one_latin_hypercube_multipliers"])
    offset = float(prior["stratum_offset"])
    prior_coordinates = {
        tuple(round((((multiplier * index) % size) + offset) / size, 12) for multiplier in multipliers)
        for index in range(size)
    }
    assert len(prior_coordinates) == size
    assert new_coordinates.isdisjoint(prior_coordinates)


def test_parent_result_is_positive_and_parent_validation_queue_is_consumed_once() -> None:
    config = _config()
    parent = config["parent_evidence"]
    summary = json.loads((ROOT / parent["formal_summary"]).read_text(encoding="utf-8"))
    assert summary["status"] == parent["required_parent_status"]
    events = [
        json.loads(line)
        for line in (ROOT / parent["formal_log"]).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    matches = [row for row in events if row.get("event") == parent["required_parent_log_event"]]
    assert len(matches) == int(parent["required_parent_log_event_count"]) == 1
    assert matches[0]["profile_ids"] == parent["required_consumed_validation_profile_ids"]
    new_ids = {
        row["profile_id"]
        for row in config["development_profiles"] + config["validation_profiles"]
    }
    assert new_ids.isdisjoint(matches[0]["profile_ids"])


def test_missingness_is_value_blind_nested_and_meets_information_minima() -> None:
    config = _config()
    observation = config["observation_process"]
    interval_ends = np.arange(1260, 3601, 60, dtype=np.int64)
    assert len(interval_ends) == 40
    delays = np.asarray(observation["sensor_delay_seconds"], dtype=np.int64)
    missing_count = int(observation["missingness"]["missing_slots_per_sensor"])

    cohorts = (
        (len(config["development_profiles"]) * 2, int(observation["development_missingness_seed"])),
        (len(config["validation_profiles"]) * 2, int(observation["validation_missingness_seed"])),
    )
    for reference_count, base_seed in cohorts:
        for ordinal in range(reference_count):
            rng = np.random.default_rng(base_seed + ordinal)
            retained = np.ones((40, 3), dtype=bool)
            for sensor_index in range(3):
                retained[rng.choice(40, size=missing_count, replace=False), sensor_index] = False
            assert int(np.count_nonzero(~retained)) == 24
            available = {}
            for issue_time in observation["issue_times_seconds"]:
                clock = interval_ends[:, None] + delays[None, :] <= int(issue_time)
                available[int(issue_time)] = retained & clock
            assert np.all(available[2100] <= available[2700])
            assert int(np.count_nonzero(available[2100])) >= int(
                observation["missingness"]["minimum_available_slots_at_2100"]
            )
            assert int(np.count_nonzero(available[2700])) >= int(
                observation["missingness"]["minimum_available_slots_at_2700"]
            )


def test_methods_scores_and_complete_budget_are_exact() -> None:
    config = _config()
    methods = config["methods"]
    assert [method["method_id"] for method in methods] == [
        "ES_MDA",
        "SC_4DVAR_LAPLACE",
        "RESAMPLE_MOVE_SMC",
    ]
    assert all(int(method["posterior_draw_count"]) == 512 for method in methods)
    es_mda = methods[0]
    assert np.isclose(sum(1.0 / value for value in es_mda["issue_2100_inflation_factors"]), 1.0)
    assert np.isclose(sum(1.0 / value for value in es_mda["issue_2700_inflation_factors"]), 1.0)
    assert len(config["estimands"]["semantic_components"]) == 3
    recovery = config["estimands"]["semantic_components"][2]
    assert recovery["target_times_by_issue"] == {
        "2100": [2100, 2400, 2700, 3000, 3300, 3600],
        "2700": [2700, 3000, 3300, 3600],
    }
    four_dvar = methods[1]
    assert 2 * (
        int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"])
        + int(four_dvar["posterior_predictive_call_count_per_issue_time"])
    ) == int(config["resource_contract"]["full_horizon_ltm_forward_call_cap_per_method_reference"])
    smc = methods[2]
    smc_per_issue = (
        int(smc["tempering_move_stages_per_issue_time"])
        * int(smc["move_sweeps_per_tempering_bridge"])
        * int(smc["proposal_forward_calls_per_sweep"])
        + int(smc["posterior_predictive_call_count_per_issue_time"])
    )
    assert smc_per_issue == 2048
    assert 2 * smc_per_issue == int(
        config["resource_contract"]["full_horizon_ltm_forward_call_cap_per_method_reference"]
    )
    assert smc["tempering_bridge_target"] == "CONDITIONAL_ESS"

    budget = config["resource_contract"]
    reference_count = 2 * (
        len(config["development_profiles"]) + len(config["validation_profiles"])
    )
    method_reference_count = reference_count * len(methods)
    method_calls = method_reference_count * int(
        budget["full_horizon_ltm_forward_call_cap_per_method_reference"]
    )
    assert reference_count == int(budget["complete_ctm_reference_count"]) == 26
    assert method_reference_count == int(budget["complete_method_reference_count"]) == 78
    assert method_calls == int(budget["complete_method_ltm_request_cap"]) == 319_488
    ltm_cap = (
        method_calls
        + int(budget["shared_prior_bank_ltm_call_cap"])
        + int(budget["post_reference_truth_ltm_call_count"])
    )
    assert ltm_cap == int(budget["complete_ltm_run_cap_without_cache_hits"]) == 320_538
    ltm_steps = ltm_cap * int(config["physics"]["ltm_solver_steps_per_forward_call"])
    assert ltm_steps == int(budget["complete_ltm_solver_step_cap"]) == 1_153_936_800
    assert ltm_steps * int(config["physics"]["link_count"]) == int(
        budget["complete_ltm_link_step_cap"]
    )
    ctm_steps = reference_count * int(config["physics"]["ctm_solver_steps_per_reference"])
    assert ctm_steps == int(budget["complete_ctm_solver_steps"]) == 374_400
    assert ltm_steps + ctm_steps == int(budget["complete_total_solver_step_cap"])
    assert ltm_cap + reference_count == int(budget["complete_total_run_cap"])
