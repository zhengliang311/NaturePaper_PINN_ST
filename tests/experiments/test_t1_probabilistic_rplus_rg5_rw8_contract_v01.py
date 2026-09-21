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

    seed_contract = observation["seed_sequence_contract"]
    component_keys = []
    cohorts = (
        ("DEVELOPMENT", len(config["development_profiles"]) * 2),
        ("VALIDATION", len(config["validation_profiles"]) * 2),
    )
    for cohort, reference_count in cohorts:
        for ordinal in range(reference_count):
            for process in ("MISSINGNESS", "POISSON_COUNTS"):
                component_keys.append(
                    (
                        int(seed_contract["master_seed"]),
                        int(seed_contract["cohort_codes"][cohort]),
                        ordinal,
                        int(seed_contract["process_codes"][process]),
                    )
                )
            rng = np.random.default_rng(np.random.SeedSequence(component_keys[-2]))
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
    assert len(component_keys) == int(
        seed_contract["expected_unique_component_key_count"]
    ) == 52
    assert len(set(component_keys)) == 52
    assert seed_contract["reference_ordinal_mapping"] == (
        "2 * zero_based_profile_index + fixed_mechanism_index"
    )
    assert seed_contract["fixed_mechanism_order"] == [
        "SUPPLY_LOSS",
        "FLOW_EQUIVALENT_DEMAND_CONTRACTION",
    ]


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
    assert recovery["target_times_by_issue_and_mechanism"] == {
        "2100": {
            "SUPPLY_LOSS": [2100, 2400, 2700, 3000],
            "FLOW_EQUIVALENT_DEMAND_CONTRACTION": [2100, 2400, 2700],
        },
        "2700": {
            "SUPPLY_LOSS": [2700, 3000],
            "FLOW_EQUIVALENT_DEMAND_CONTRACTION": [2700],
        },
    }
    assert config["estimands"]["coverage_aggregation"] == (
        "AVERAGE_WITHIN_REFERENCE_TARGETS_THEN_EQUAL_WEIGHT_REFERENCES"
    )
    four_dvar = methods[1]
    assert config["execution_policy"]["required_scipy_version"] == "1.17.1"
    assert four_dvar["prior_start_indices"] == list(range(0, 512, 8))
    assert four_dvar["starts_are_fixed_subset_of_common_prior"] is True
    assert four_dvar["parameter_bounds"] == "NORMALIZED_UNIT_CUBE"
    assert four_dvar["optimizer"] == "SCIPY_1.17.1_L_BFGS_B"
    assert four_dvar["jacobian"] == "2-point"
    assert float(four_dvar["finite_difference_relative_step"]) == 1e-4
    assert four_dvar["optimizer_options"] == {
        "ftol": 1e-9,
        "gtol": 1e-5,
        "maxls": 5,
        "maxcor": 10,
    }
    assert int(four_dvar["hard_objective_call_cap_per_start"]) == 23
    assert four_dvar["hard_cap_termination"] == (
        "NORMAL_PER_PATH_STOP_USE_DETERMINISTIC_BEST_EVALUATED_POINT"
    )
    assert four_dvar["issue_2100_objective"] == (
        "COMMON_PRIOR_PLUS_ALL_AVAILABLE_OBSERVATION_LIKELIHOOD_THROUGH_2100"
    )
    assert four_dvar["issue_2700_objective"] == (
        "COMMON_PRIOR_PLUS_ALL_AVAILABLE_OBSERVATION_LIKELIHOOD_THROUGH_2700_WITHOUT_DUPLICATING_ANY_RECORD"
    )
    assert int(four_dvar["optimizer_objective_call_cap_per_issue_time"]) == 64 * 23
    assert int(four_dvar["hessian_objective_call_count_per_issue_time"]) == 19
    assert int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"]) == 1491
    assert 2 * (1491 + 512) == 4006 < int(
        config["resource_contract"]["full_horizon_ltm_forward_call_cap_per_method_reference"]
    )
    assert four_dvar["hessian_mode_required_in_closed_box"] == [0.01, 0.99]
    assert four_dvar["hessian_regularization_allowed"] is False
    assert int(four_dvar["posterior_draw_proposal_cap_per_issue_time"]) == 1_000_000
    assert int(four_dvar["posterior_predictive_call_count_per_issue_time"]) == int(
        four_dvar["posterior_draw_count"]
    ) == 512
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
    assert smc["proposal_covariance"] == (
        "DIAGONAL_OF_WEIGHTED_COORDINATE_VARIANCES_TIMES_2.38_SQUARED_OVER_3"
    )
    assert smc["proposal_boundary_handling"] == "COORDINATEWISE_TRIANGULAR_REFLECTION"
    assert smc["reporting_draw_construction"] == (
        "FINAL_PER_ISSUE_SYSTEMATIC_RESAMPLE_TO_512_EQUAL_WEIGHT_DRAWS"
    )
    assert smc["reporting_resample_changes_sequential_state"] is False
    streams = config["method_random_stream_contract"]
    assert streams["purpose_stage_count_per_issue_by_method"] == {
        "ES_MDA": {"ES_MDA_OBSERVATION_PERTURBATION": 3},
        "SC_4DVAR_LAPLACE": {"FOUR_DVAR_LAPLACE_PROPOSAL": 1},
        "RESAMPLE_MOVE_SMC": {
            "SMC_SYSTEMATIC_RESAMPLING": 3,
            "SMC_MOVE_PROPOSAL": 3,
            "SMC_MOVE_ACCEPTANCE": 3,
            "SMC_REPORTING_RESAMPLE": 1,
        },
    }
    assert int(streams["expected_unique_component_key_count"]) == 728

    scoring = config["estimands"]["scoring_contract"]
    assert scoring["future_state_normalization_vehicles_per_60_seconds_by_sensor"] == [
        28.84615384615385
    ] * 3
    assert scoring["skill_formula"] == "1 - method_score / common_prior_score"
    assert scoring["quantile_method"] == "LINEAR"
    assert float(scoring["comparison_absolute_tolerance"]) == 1e-12
    assert scoring["latency_is_reported_but_never_used_for_selection"] is True
    assert config["execution_policy"][
        "all_references_and_methods_share_one_host_and_environment"
    ] is True
    assert config["development_rule"]["tie_break"] == (
        "WITHIN_1E-12_USE_FIXED_METHOD_ORDER_ONLY"
    )
    assert set(config["run_statuses"].values()) == {
        "DEVELOPMENT_CONDITIONAL_SYNTHETIC_RPLUS_QUALIFIED_RW_AUTHORIZED",
        "DEVELOPMENT_CONDITIONAL_SYNTHETIC_RPLUS_NOT_QUALIFIED_RW_NOT_RUN",
        "ONE_SHOT_CONDITIONAL_SYNTHETIC_RPLUS_QUALIFIED",
        "ONE_SHOT_CONDITIONAL_SYNTHETIC_RPLUS_NOT_QUALIFIED",
        "TECHNICAL_INVALIDITY",
        "PHYSICAL_INVALIDITY",
    }

    budget = config["resource_contract"]
    reference_count = 2 * (
        len(config["development_profiles"]) + len(config["validation_profiles"])
    )
    method_reference_count = reference_count * len(methods)
    es_mda_per_reference = 2 * (
        int(methods[0]["ensemble_size"])
        * int(methods[0]["issue_2100_assimilations"])
        + int(methods[0]["posterior_draw_count"])
    )
    four_dvar_per_reference = 2 * (
        int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"])
        + int(four_dvar["posterior_predictive_call_count_per_issue_time"])
    )
    smc_per_reference = 2 * smc_per_issue
    assert es_mda_per_reference == smc_per_reference == 4096
    assert four_dvar_per_reference == 4006
    method_calls = reference_count * (
        es_mda_per_reference + four_dvar_per_reference + smc_per_reference
    )
    assert reference_count == int(budget["complete_ctm_reference_count"]) == 26
    assert method_reference_count == int(budget["complete_method_reference_count"]) == 78
    assert method_calls == int(budget["complete_method_ltm_request_cap"]) == 317_148
    ltm_cap = (
        method_calls
        + int(budget["shared_prior_bank_ltm_call_cap"])
        + int(budget["post_reference_truth_ltm_call_count"])
    )
    assert ltm_cap == int(budget["complete_ltm_run_cap_without_cache_hits"]) == 318_198
    ltm_steps = ltm_cap * int(config["physics"]["ltm_solver_steps_per_forward_call"])
    assert ltm_steps == int(budget["complete_ltm_solver_step_cap"]) == 1_145_512_800
    assert ltm_steps * int(config["physics"]["link_count"]) == int(
        budget["complete_ltm_link_step_cap"]
    )
    ctm_steps = reference_count * int(config["physics"]["ctm_solver_steps_per_reference"])
    assert ctm_steps == int(budget["complete_ctm_solver_steps"]) == 374_400
    assert ltm_steps + ctm_steps == int(budget["complete_total_solver_step_cap"])
    assert ltm_cap + reference_count == int(budget["complete_total_run_cap"])
