from __future__ import annotations

import copy
import importlib.util
import inspect
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = (
    ROOT / "scripts/experiments/run_t1_probabilistic_rplus_rg5_rw8_v01.py"
)
CONFIG_PATH = ROOT / "configs/physics/t1_probabilistic_rplus_rg5_rw8_v0.1.json"


def _load_runner():
    specification = importlib.util.spec_from_file_location(
        "t1_probabilistic_rplus_algorithms_under_test", RUNNER_PATH
    )
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


RUNNER = _load_runner()


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _fake_full_horizon_counts(point: np.ndarray) -> np.ndarray:
    normalized = np.asarray(point, dtype=np.float64)
    features = np.zeros((120, 3), dtype=np.float64)
    features[np.arange(120), np.arange(120) % 3] = 8.0
    transformed = 20.0 + features @ (normalized - 0.5)
    return ((transformed / 2.0) ** 2 - 3.0 / 8.0).reshape(40, 3)


def _fake_trajectory_record(point: np.ndarray) -> object:
    return RUNNER.TrajectoryRecord(
        _fake_full_horizon_counts(point),
        {
            "hard_violation_count": 0,
            "nonfinite_value_count": 0,
            "maximum_relative_ledger_error": 0.0,
        },
        {
            "solver_steps": 3600,
            "link_steps": 18000,
            "sending_and_receiving_evaluations": 36000,
            "internal_node_steps": 7200,
            "external_boundary_steps": 14400,
        },
        True,
    )


def _fake_method_inputs() -> tuple[dict, dict, object, np.ndarray, list[object]]:
    config = _config()
    reference = {
        "reference_id": "FAKE::RG01::SUPPLY_LOSS",
        "analysis_cohort": "DEVELOPMENT",
        "reference_ordinal": 0,
        "truth_mechanism": "SUPPLY_LOSS",
        "truth_normalized": [0.5, 0.5, 0.5],
    }
    truth = _fake_full_horizon_counts(np.asarray(reference["truth_normalized"]))
    ends = RUNNER.interval_end_seconds(1200, 3600, 60)
    retained = np.ones((40, 3), dtype=bool)
    available = {
        issue: RUNNER.availability_mask(
            retained,
            interval_ends_seconds=ends,
            sensor_delay_seconds=(0, 60, 120),
            issue_time_seconds=issue,
        )
        for issue in (2100, 2700)
    }
    packets = {
        issue: RUNNER.assimilation_packet(
            "SUPPLY_LOSS", issue, truth, available[issue]
        )
        for issue in (2100, 2700)
    }
    bundle = RUNNER.ObservationBundle(
        truth.copy(),
        retained,
        available,
        packets,
        RUNNER.incremental_assimilation_packet(
            "SUPPLY_LOSS", 2700, truth, available[2100], available[2700]
        ),
    )
    prior = RUNNER.rank_one_latin_hypercube(
        ensemble_size=512, multipliers=(1, 173, 311), stratum_offset=0.5
    )
    records = [_fake_trajectory_record(point) for point in prior]
    return config, reference, bundle, prior, records


def test_anscombe_crps_and_marginal_coverage_are_numerically_exact() -> None:
    values = np.asarray([0.0, 1.0, 9.0])
    assert np.allclose(
        RUNNER.anscombe_transform(values), 2.0 * np.sqrt(values + 3.0 / 8.0)
    )
    with pytest.raises(ValueError, match="nonnegative"):
        RUNNER.anscombe_transform([-1.0])

    draws = np.asarray([[0.0, 3.0], [1.0, 4.0], [2.0, 5.0]])
    target = np.asarray([1.0, 6.0])
    pairwise = np.abs(draws[:, None, :] - draws[None, :, :])
    expected = np.mean(np.abs(draws - target), axis=0) - 0.5 * np.mean(
        pairwise, axis=(0, 1)
    )
    assert np.allclose(RUNNER.empirical_crps(draws, target), expected)

    coverage_draws = np.column_stack((np.arange(10.0), np.arange(10.0)))
    summary = RUNNER.central_interval_coverage(
        coverage_draws, np.asarray([4.5, 20.0]), 0.8
    )
    assert summary.nominal_level == 0.8
    assert np.array_equal(summary.covered, np.asarray([True, False]))
    assert summary.empirical_coverage == 0.5
    assert summary.mean_interval_width > 0.0


def test_mcar_count_generation_and_issue_packets_hide_unavailable_values() -> None:
    full_config = _config()
    config = full_config["observation_process"]
    missingness_seed = RUNNER.observation_seed_sequence(
        full_config,
        cohort="DEVELOPMENT",
        reference_ordinal=0,
        process="MISSINGNESS",
    )
    retained = RUNNER.mcar_retained_mask(
        total_slots_per_sensor=40,
        sensor_count=3,
        missing_slots_per_sensor=8,
        seed=missingness_seed,
    )
    assert retained.shape == (40, 3)
    assert np.array_equal(np.count_nonzero(~retained, axis=0), np.asarray([8, 8, 8]))
    ends = RUNNER.interval_end_seconds(1200, 3600, 60)
    available_2100 = RUNNER.availability_mask(
        retained,
        interval_ends_seconds=ends,
        sensor_delay_seconds=(0, 60, 120),
        issue_time_seconds=2100,
    )
    available_2700 = RUNNER.availability_mask(
        retained,
        interval_ends_seconds=ends,
        sensor_delay_seconds=(0, 60, 120),
        issue_time_seconds=2700,
    )
    assert np.all(available_2100 <= available_2700)
    assert np.count_nonzero(available_2100) >= 30
    assert np.count_nonzero(available_2700) >= 55

    means = np.arange(120, dtype=np.float64).reshape(40, 3) / 4.0
    changed_only_where_missing = means.copy()
    changed_only_where_missing[~retained] += 10_000.0
    count_seed = RUNNER.observation_seed_sequence(
        full_config,
        cohort="DEVELOPMENT",
        reference_ordinal=0,
        process="POISSON_COUNTS",
    )
    observed = RUNNER.generate_poisson_count_realisation(
        means, retained, seed=count_seed
    )
    observed_changed = RUNNER.generate_poisson_count_realisation(
        changed_only_where_missing,
        retained,
        seed=RUNNER.observation_seed_sequence(
            full_config,
            cohort="DEVELOPMENT",
            reference_ordinal=0,
            process="POISSON_COUNTS",
        ),
    )
    assert np.array_equal(observed[retained], observed_changed[retained])
    assert np.all(np.isnan(observed[~retained]))

    early = RUNNER.assimilation_packet(
        "SUPPLY_LOSS", 2100, observed, available_2100
    )
    incremental = RUNNER.incremental_assimilation_packet(
        "SUPPLY_LOSS", 2700, observed, available_2100, available_2700
    )
    assert set(early.flat_indices).isdisjoint(incremental.flat_indices)
    assert len(early.flat_indices) == np.count_nonzero(available_2100)
    assert len(incremental.flat_indices) == np.count_nonzero(
        available_2700 & ~available_2100
    )
    assert np.all(np.isfinite(early.transformed_counts))
    assert RUNNER.AssimilationPacket._fields == (
        "candidate_mechanism",
        "issue_time_seconds",
        "flat_indices",
        "transformed_counts",
    )


def test_common_prior_reflection_and_recovery_estimand() -> None:
    bank = RUNNER.rank_one_latin_hypercube(
        ensemble_size=512, multipliers=(1, 173, 311), stratum_offset=0.5
    )
    assert bank.shape == (512, 3)
    assert np.all((bank > 0.0) & (bank < 1.0))
    assert all(np.unique(bank[:, axis]).size == 512 for axis in range(3))
    reflected = RUNNER.triangular_reflect(
        np.asarray([-2.2, -0.2, 0.2, 1.2, 2.2, 3.2])
    )
    assert np.allclose(reflected, [0.2, 0.2, 0.2, 0.8, 0.2, 0.8])

    point = np.asarray([0.5, 0.5, 0.5])
    # p=0.25, recovery [2100,2700].
    times = np.asarray([1199.0, 1200.0, 2099.0, 2100.0, 2400.0, 2700.0])
    supply = RUNNER.recovery_factor("SUPPLY_LOSS", point, times)
    demand = RUNNER.recovery_factor(
        "FLOW_EQUIVALENT_DEMAND_CONTRACTION", point, times
    )
    assert np.allclose(supply, [1.0, 0.25, 0.25, 0.25, 0.625, 1.0])
    assert np.allclose(demand, np.minimum(1.0, (16.0 / 9.0) * supply))

    ends = RUNNER.interval_end_seconds(1200, 3600, 60)
    assert np.array_equal(
        ends[RUNNER.future_interval_mask(ends, issue_time_seconds=2100, evaluation_end_seconds=3600)],
        np.arange(2160, 3601, 60),
    )
    assert RUNNER.skill_score(0.8, 1.0) == pytest.approx(0.2)
    selected = RUNNER.select_development_method(
        {"ES_MDA": 0.8, "SC_4DVAR_LAPLACE": 0.8 - 5e-13, "RESAMPLE_MOVE_SMC": 0.9},
        ("ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"),
        fixed_method_order=("ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"),
        comparison_tolerance=1e-12,
    )
    assert selected == "ES_MDA"

    assert RUNNER.select_development_method(
        {"RESAMPLE_MOVE_SMC": 0.4, "ES_MDA": 0.8, "SC_4DVAR_LAPLACE": 0.6},
        ("SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC", "ES_MDA"),
        fixed_method_order=("ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"),
        comparison_tolerance=1e-12,
    ) == "RESAMPLE_MOVE_SMC"
    assert RUNNER.select_development_method(
        {"RESAMPLE_MOVE_SMC": 0.1, "ES_MDA": 0.8, "SC_4DVAR_LAPLACE": 0.6},
        ("SC_4DVAR_LAPLACE", "ES_MDA"),
        fixed_method_order=("ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"),
        comparison_tolerance=1e-12,
    ) == "SC_4DVAR_LAPLACE"

    seed_a = RUNNER.method_seed_components(
        _config(),
        method_id="RESAMPLE_MOVE_SMC",
        cohort="DEVELOPMENT",
        reference_ordinal=0,
        issue_time_seconds=2100,
        purpose="SMC_MOVE_PROPOSAL",
        stage_index=0,
    )
    seed_b = RUNNER.method_seed_components(
        _config(),
        method_id="RESAMPLE_MOVE_SMC",
        cohort="DEVELOPMENT",
        reference_ordinal=0,
        issue_time_seconds=2100,
        purpose="SMC_MOVE_PROPOSAL",
        stage_index=1,
    )
    assert seed_a != seed_b


def test_scoring_keeps_components_and_references_equally_weighted() -> None:
    config = _config()
    truth_parameters = np.asarray([0.5, 0.5, 0.5])
    truth_counts = np.full((40, 3), 10.0)
    perfect = RUNNER.PosteriorIssueResult(
        np.tile(truth_parameters, (512, 1)),
        np.tile(truth_counts, (512, 1, 1)),
        {},
    )
    shifted = RUNNER.PosteriorIssueResult(
        np.tile(np.asarray([0.8, 0.8, 0.8]), (512, 1)),
        np.full((512, 40, 3), 20.0),
        {},
    )
    perfect_scores = {
        str(issue): RUNNER.score_posterior_issue(
            config,
            candidate_mechanism="SUPPLY_LOSS",
            truth_normalized=truth_parameters,
            truth_interval_counts=truth_counts,
            issue_time_seconds=issue,
            posterior=perfect,
        )
        for issue in (2100, 2700)
    }
    shifted_scores = {
        str(issue): RUNNER.score_posterior_issue(
            config,
            candidate_mechanism="SUPPLY_LOSS",
            truth_normalized=truth_parameters,
            truth_interval_counts=truth_counts,
            issue_time_seconds=issue,
            posterior=shifted,
        )
        for issue in (2100, 2700)
    }
    assert perfect_scores["2100"]["primary_score"] == pytest.approx(0.0)
    assert all(
        value == pytest.approx(0.0)
        for value in perfect_scores["2700"]["component_crps"].values()
    )
    aggregate = RUNNER.aggregate_scored_references(
        [perfect_scores, shifted_scores]
    )
    for issue in ("2100", "2700"):
        assert aggregate["issues"][issue]["primary_score"] == pytest.approx(
            shifted_scores[issue]["primary_score"] / 2.0
        )
        assert aggregate["issues"][issue]["primary_score"] == pytest.approx(
            np.mean(
                list(aggregate["issues"][issue]["component_crps"].values())
            )
        )
        severity_coverage = aggregate["issues"][issue]["coverage"][
            "EVENT_SEVERITY"
        ]["0.8"]
        assert severity_coverage["target_count"] == 2
        assert severity_coverage["covered_count"] == 1


def test_recovery_targets_exclude_structurally_constant_coordinates() -> None:
    config = _config()
    prior = RUNNER._validate_contract(copy.deepcopy(config))["prior_bank"]
    expected_counts = {
        (2100, "SUPPLY_LOSS"): 4,
        (2100, "FLOW_EQUIVALENT_DEMAND_CONTRACTION"): 3,
        (2700, "SUPPLY_LOSS"): 2,
        (2700, "FLOW_EQUIVALENT_DEMAND_CONTRACTION"): 1,
    }
    for (issue, mechanism), expected_count in expected_counts.items():
        times = RUNNER.recovery_target_times(
            config,
            candidate_mechanism=mechanism,
            issue_time_seconds=issue,
        )
        assert times.size == expected_count
        values = np.stack(
            [RUNNER.recovery_factor(mechanism, point, times) for point in prior]
        )
        assert np.all(np.ptp(values, axis=0) > 1e-12)

    supply_constants = np.stack(
        [
            RUNNER.recovery_factor("SUPPLY_LOSS", point, [3300, 3600])
            for point in prior
        ]
    )
    demand_constants = np.stack(
        [
            RUNNER.recovery_factor(
                "FLOW_EQUIVALENT_DEMAND_CONTRACTION",
                point,
                [3000, 3300, 3600],
            )
            for point in prior
        ]
    )
    assert np.array_equal(np.ptp(supply_constants, axis=0), np.zeros(2))
    assert np.array_equal(np.ptp(demand_constants, axis=0), np.zeros(3))


def _synthetic_aggregate(
    *, primary_2100: float, primary_2700: float, reference_count: int
) -> dict:
    def issue(primary: float) -> dict:
        return {
            "reference_count": reference_count,
            "primary_score": primary,
            "component_crps": {
                "FUTURE_TRAFFIC_STATE": primary,
                "EVENT_SEVERITY": primary,
                "RECOVERY_TRAJECTORY": primary,
            },
            "coverage": {
                component: {
                    str(level): {
                        "nominal_level": level,
                        "empirical_coverage": level,
                    }
                    for level in (0.8, 0.9)
                }
                for component in (
                    "FUTURE_TRAFFIC_STATE",
                    "EVENT_SEVERITY",
                    "RECOVERY_TRAJECTORY",
                )
            },
        }

    return {
        "reference_count": reference_count,
        "issues": {"2100": issue(primary_2100), "2700": issue(primary_2700)},
    }


def test_qualification_applies_cohort_specific_rules_without_switching_metrics() -> None:
    config = _config()
    prior = _synthetic_aggregate(
        primary_2100=1.0, primary_2700=1.0, reference_count=10
    )
    method = _synthetic_aggregate(
        primary_2100=1.04, primary_2700=0.8, reference_count=10
    )
    result = RUNNER.assess_method_qualification(
        config,
        cohort="DEVELOPMENT",
        method_aggregate=method,
        prior_aggregate=prior,
        expected_reference_count=10,
        failure_count=0,
        hard_invalidity_count=0,
    )
    assert result["qualified"] is True

    incomplete = RUNNER.assess_method_qualification(
        config,
        cohort="DEVELOPMENT",
        method_aggregate={**method, "reference_count": 9},
        prior_aggregate=prior,
        expected_reference_count=10,
        failure_count=1,
        hard_invalidity_count=0,
    )
    assert incomplete["qualified"] is False
    assert incomplete["checks"]["all_references_evaluable"] is False

    validation_prior = _synthetic_aggregate(
        primary_2100=1.0, primary_2700=1.0, reference_count=16
    )
    validation_method = _synthetic_aggregate(
        primary_2100=1.01, primary_2700=0.8, reference_count=16
    )
    validation = RUNNER.assess_method_qualification(
        config,
        cohort="VALIDATION",
        method_aggregate=validation_method,
        prior_aggregate=validation_prior,
        expected_reference_count=16,
        failure_count=0,
        hard_invalidity_count=0,
    )
    assert validation["qualified"] is False
    assert validation["checks"]["issue_2100_requirement"] is False


def test_parent_evidence_admission_is_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    texts = {
        "SUMMARY": json.dumps(
            {
                "status": config["parent_evidence"]["required_parent_status"],
                "validation": {"profiles_consumed": True},
            }
        ),
        "LOG": "",
    }

    class MemoryPath:
        def __init__(self, key: str) -> None:
            self.key = key

        def read_text(self, *, encoding: str) -> str:
            assert encoding == "utf-8"
            return texts[self.key]

    monkeypatch.setattr(RUNNER, "_project_path", lambda value: MemoryPath(str(value)))
    expected_profiles = config["parent_evidence"][
        "required_consumed_validation_profile_ids"
    ]
    event = {
        "event": config["parent_evidence"]["required_parent_log_event"],
        "profile_ids": expected_profiles,
        "reference_count": 16,
        "reference_ids": [f"REF-{index}" for index in range(16)],
    }
    texts["LOG"] = json.dumps(event) + "\n"
    config["parent_evidence"]["formal_summary"] = "SUMMARY"
    config["parent_evidence"]["formal_log"] = "LOG"
    admitted = RUNNER._admit_parent_evidence(config)
    assert admitted["validation_reference_count"] == 16

    bad_status = copy.deepcopy(config)
    texts["SUMMARY"] = json.dumps(
        {"status": "NEGATIVE", "validation": {"profiles_consumed": True}}
    )
    with pytest.raises(RuntimeError, match="positive status"):
        RUNNER._admit_parent_evidence(bad_status)

    texts["SUMMARY"] = json.dumps(
        {
            "status": config["parent_evidence"]["required_parent_status"],
            "validation": {"profiles_consumed": True},
        }
    )
    texts["LOG"] = ""
    with pytest.raises(RuntimeError, match="event count"):
        RUNNER._admit_parent_evidence(config)

    texts["LOG"] = json.dumps(event) + "\n" + json.dumps(event) + "\n"
    with pytest.raises(RuntimeError, match="event count"):
        RUNNER._admit_parent_evidence(config)

    wrong = {**event, "profile_ids": ["W01"]}
    texts["LOG"] = json.dumps(wrong) + "\n"
    with pytest.raises(RuntimeError, match="payload"):
        RUNNER._admit_parent_evidence(config)


def _canned_reference_scores(primary_2100: float, primary_2700: float) -> dict:
    def issue(issue_time: int, primary: float) -> dict:
        target_counts = {
            "FUTURE_TRAFFIC_STATE": 10,
            "EVENT_SEVERITY": 10,
            "RECOVERY_TRAJECTORY": 10,
        }
        return {
            "issue_time_seconds": issue_time,
            "posterior_draw_count": 512,
            "component_crps": {
                component: primary for component in target_counts
            },
            "primary_score": primary,
            "coverage": {
                component: {
                    "0.8": {
                        "nominal_level": 0.8,
                        "covered_count": 8,
                        "target_count": count,
                        "empirical_coverage": 0.8,
                        "interval_width_sum": float(count),
                        "mean_interval_width": 1.0,
                    },
                    "0.9": {
                        "nominal_level": 0.9,
                        "covered_count": 9,
                        "target_count": count,
                        "empirical_coverage": 0.9,
                        "interval_width_sum": float(count),
                        "mean_interval_width": 1.0,
                    },
                }
                for component, count in target_counts.items()
            },
        }

    return {
        "2100": issue(2100, primary_2100),
        "2700": issue(2700, primary_2700),
    }


def test_coverage_aggregation_equal_weights_references_not_target_coordinates() -> None:
    first = _canned_reference_scores(0.2, 0.2)
    second = _canned_reference_scores(0.2, 0.2)
    first_summary = first["2700"]["coverage"]["RECOVERY_TRAJECTORY"]["0.8"]
    second_summary = second["2700"]["coverage"]["RECOVERY_TRAJECTORY"]["0.8"]
    first_summary.update(
        {
            "covered_count": 0,
            "target_count": 1,
            "empirical_coverage": 0.0,
            "interval_width_sum": 2.0,
            "mean_interval_width": 2.0,
        }
    )
    second_summary.update(
        {
            "covered_count": 3,
            "target_count": 3,
            "empirical_coverage": 1.0,
            "interval_width_sum": 3.0,
            "mean_interval_width": 1.0,
        }
    )
    aggregate = RUNNER.aggregate_scored_references([first, second])
    summary = aggregate["issues"]["2700"]["coverage"]["RECOVERY_TRAJECTORY"][
        "0.8"
    ]
    assert summary["reference_count"] == 2
    assert summary["empirical_coverage"] == pytest.approx(0.5)
    assert summary["pooled_target_empirical_coverage"] == pytest.approx(0.75)
    assert summary["mean_interval_width"] == pytest.approx(1.5)
    assert summary["pooled_target_mean_interval_width"] == pytest.approx(1.25)
    assert summary["aggregation"] == "EQUAL_REFERENCE_WEIGHT"


class _CannedPhysics:
    def __init__(self) -> None:
        self.ctm_calls: list[tuple[str, tuple[float, ...]]] = []
        self.ltm_calls: list[tuple[str, tuple[float, ...]]] = []

    def exact_ltm_record(self, mechanism: str, point) -> object:
        normalized = tuple(float(value) for value in point)
        self.ltm_calls.append((mechanism, normalized))
        return _fake_trajectory_record(np.asarray(normalized))

    def ctm_reference(self, mechanism: str, point) -> tuple[np.ndarray, dict]:
        normalized = tuple(float(value) for value in point)
        self.ctm_calls.append((mechanism, normalized))
        return _fake_full_horizon_counts(np.asarray(normalized)), {
            "cfl": 0.8,
            "hard_violation_count": 0,
            "nonfinite_value_count": 0,
            "maximum_relative_ledger_error": 0.0,
            "budget": {"solver_steps": 14400, "ctm_cell_updates": 5_760_000},
        }


def _canned_batch_runner(
    config: dict,
    physics: _CannedPhysics,
    trace: list[str],
    *,
    development_positive: bool,
    fail_first_validation_ctm: bool = False,
):
    method_order = [row["method_id"] for row in config["methods"]]

    def run(references, _prior_bank):
        results = []
        for index, reference in enumerate(references):
            cohort = reference["analysis_cohort"]
            trace.append(f"CTM:{cohort}:{reference['reference_id']}")
            if cohort == "VALIDATION" and index == 0 and fail_first_validation_ctm:
                raise RUNNER.PhysicalInvalidity("canned first validation CTM failure")
            _, ctm = physics.ctm_reference(
                reference["truth_mechanism"], reference["truth_normalized"]
            )
            if cohort == "DEVELOPMENT" and not development_positive:
                primary = {method_id: (1.0, 1.0) for method_id in method_order}
            elif cohort == "DEVELOPMENT":
                primary = {
                    "ES_MDA": (0.95, 0.70),
                    "SC_4DVAR_LAPLACE": (0.95, 0.80),
                    "RESAMPLE_MOVE_SMC": (1.00, 1.00),
                }
            else:
                primary = {
                    "ES_MDA": (1.01, 0.95),
                    "SC_4DVAR_LAPLACE": (0.80, 0.50),
                    "RESAMPLE_MOVE_SMC": (1.00, 1.00),
                }
            methods = []
            for method_id in method_order:
                trace.append(f"METHOD:{cohort}:{reference['reference_id']}:{method_id}")
                methods.append(
                    {
                        "method_id": method_id,
                        "valid": True,
                        "scores": _canned_reference_scores(*primary[method_id]),
                        "budget": {
                            "request_count": 0,
                            "solver_attempt_count": 0,
                            "cache_hit_count": 0,
                            "solver_budget_totals": {},
                        },
                        "elapsed_wall_seconds": 0.0,
                        "hard_invalidity_count": 0,
                    }
                )
            trace.append(f"TRUTH:{cohort}:{reference['reference_id']}")
            truth = physics.exact_ltm_record(
                reference["truth_mechanism"], reference["truth_normalized"]
            )
            results.append(
                {
                    "reference": copy.deepcopy(reference),
                    "ctm": {"budget": ctm["budget"], "physical": {}},
                    "observation": {},
                    "common_prior_scores": _canned_reference_scores(1.0, 1.0),
                    "methods": methods,
                    "post_method_truth_ltm": {
                        "budget": truth.budget,
                        "physical": truth.physical,
                        "mean_absolute_ctm_ltm_difference_vehicles": 0.0,
                        "maximum_absolute_ctm_ltm_difference_vehicles": 0.0,
                    },
                }
            )
        return results

    return run


def test_core_admits_parent_before_building_common_prior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    physics = _CannedPhysics()

    def reject(_config):
        raise RuntimeError("parent rejected")

    monkeypatch.setattr(RUNNER, "_admit_parent_evidence", reject)
    with pytest.raises(RuntimeError, match="parent rejected"):
        RUNNER._run_experiment_core(
            config,
            validated,
            physics,
            batch_runner=lambda _references, _prior: [],
            event_sink=lambda _event, _fields: None,
        )
    assert physics.ltm_calls == []
    assert physics.ctm_calls == []


def test_negative_development_completes_matrix_and_never_consumes_validation() -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    physics = _CannedPhysics()
    trace: list[str] = []
    events: list[str] = []
    result = RUNNER._run_experiment_core(
        config,
        validated,
        physics,
        batch_runner=_canned_batch_runner(
            config, physics, trace, development_positive=False
        ),
        event_sink=lambda event, _fields: events.append(event),
    )
    assert result["status"] == config["run_statuses"][
        "development_negative_validation_not_run"
    ]
    assert len(physics.ctm_calls) == 10
    assert len([row for row in trace if row.startswith("METHOD:DEVELOPMENT")]) == 30
    assert not any("VALIDATION" in row for row in trace)
    assert "VALIDATION_QUEUE_CONSUMED" not in events
    for reference in validated["development_references"]:
        prefix = f"DEVELOPMENT:{reference['reference_id']}"
        truth_index = trace.index(f"TRUTH:{prefix}")
        assert all(
            trace.index(f"METHOD:{prefix}:{method['method_id']}") < truth_index
            for method in config["methods"]
        )


def test_validation_is_consumed_once_runs_full_matrix_and_cannot_switch_winner() -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    physics = _CannedPhysics()
    trace: list[str] = []
    events: list[str] = []

    def emit(event: str, _fields: dict) -> None:
        events.append(event)
        trace.append(f"EVENT:{event}")

    result = RUNNER._run_experiment_core(
        config,
        validated,
        physics,
        batch_runner=_canned_batch_runner(
            config, physics, trace, development_positive=True
        ),
        event_sink=emit,
    )
    assert result["development"]["selected_method"] == "ES_MDA"
    assert result["validation"]["development_selected_method"] == "ES_MDA"
    assert result["validation"]["passed"] is False
    assert result["status"] == config["run_statuses"][
        "one_shot_validation_negative"
    ]
    assert events.count("VALIDATION_QUEUE_CONSUMED") == 1
    first_validation_ctm = next(
        index for index, value in enumerate(trace) if value.startswith("CTM:VALIDATION")
    )
    assert trace.index("EVENT:VALIDATION_QUEUE_CONSUMED") < first_validation_ctm
    assert len([row for row in trace if row.startswith("METHOD:VALIDATION")]) == 48
    assert result["validation"]["methods"]["SC_4DVAR_LAPLACE"][
        "qualification"
    ]["qualified"] is True
    assert result["validation"]["methods"]["SC_4DVAR_LAPLACE"][
        "eligible_for_cohort_qualification"
    ] is False


def test_validation_consumption_persists_when_first_ctm_fails() -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    physics = _CannedPhysics()
    trace: list[str] = []
    events: list[str] = []
    progress: dict = {}
    with pytest.raises(RUNNER.PhysicalInvalidity, match="first validation"):
        RUNNER._run_experiment_core(
            config,
            validated,
            physics,
            batch_runner=_canned_batch_runner(
                config,
                physics,
                trace,
                development_positive=True,
                fail_first_validation_ctm=True,
            ),
            event_sink=lambda event, _fields: events.append(event),
            progress_sink=progress,
        )
    assert events.count("VALIDATION_QUEUE_CONSUMED") == 1
    assert progress["development_selected_method"] == "ES_MDA"
    assert progress["development_completed_reference_accounting"][
        "reference_count"
    ] == 10
    assert progress["development_completed_reference_accounting"][
        "method_reference_count"
    ] == 30
    merged = RUNNER._partial_run_accounting_for_failure(
        progress,
        failed_batch={"failed_reference_count": 1},
        known_failed_call_budget_totals={"solver_steps": 14_400},
    )
    assert merged["execution_progress"]["development_selected_method"] == "ES_MDA"
    assert merged["execution_progress"]["development_completed_reference_accounting"][
        "reference_count"
    ] == 10
    assert merged["failed_batch"] == {"failed_reference_count": 1}


def test_smc_full_target_and_incremental_bridge_weight_are_distinct() -> None:
    old = np.asarray([1.0, 2.0, 3.0])
    incremental = np.asarray([10.0, 20.0, 30.0])
    assert np.allclose(RUNNER.smc_log_target_values(2100, 0.4, old), 0.4 * old)
    assert np.allclose(
        RUNNER.smc_log_target_values(2700, 0.4, old, incremental),
        old + 0.4 * incremental,
    )
    initial = np.log(np.full(3, 1.0 / 3.0))
    updated = RUNNER.tempered_weight_update(
        initial, incremental, delta_beta=0.4
    )
    assert np.allclose(
        np.exp(updated),
        RUNNER.normalized_weights_from_log(initial + 0.4 * incremental),
    )
    assert not np.allclose(
        np.exp(updated),
        RUNNER.normalized_weights_from_log(initial + old + 0.4 * incremental),
    )


def test_reference_ordinals_and_method_streams_are_schedule_independent() -> None:
    config = _config()
    mechanism_order = tuple(
        config["observation_process"]["seed_sequence_contract"]["fixed_mechanism_order"]
    )
    schedule = config["method_random_stream_contract"][
        "purpose_stage_count_per_issue_by_method"
    ]
    component_keys: list[tuple[int, int, int, int, int, int]] = []
    for cohort, profile_key in (
        ("DEVELOPMENT", "development_profiles"),
        ("VALIDATION", "validation_profiles"),
    ):
        ordinals = [
            RUNNER.canonical_reference_ordinal(
                config,
                cohort=cohort,
                profile_id=profile["profile_id"],
                mechanism=mechanism,
            )
            for profile in config[profile_key]
            for mechanism in mechanism_order
        ]
        assert ordinals == list(range(2 * len(config[profile_key])))
        for method_id, purpose_schedule in schedule.items():
            for ordinal in ordinals:
                for issue_time in (2100, 2700):
                    for purpose, stage_count in purpose_schedule.items():
                        for stage_index in range(stage_count):
                            component_keys.append(
                                RUNNER.method_seed_components(
                                    config,
                                    method_id=method_id,
                                    cohort=cohort,
                                    reference_ordinal=ordinal,
                                    issue_time_seconds=issue_time,
                                    purpose=purpose,
                                    stage_index=stage_index,
                                )
                            )
    expected_count = config["method_random_stream_contract"][
        "expected_unique_component_key_count"
    ]
    assert len(component_keys) == len(set(component_keys)) == expected_count == 728
    forward = {
        key: np.random.default_rng(np.random.SeedSequence(key)).standard_normal(4)
        for key in component_keys
    }
    reverse = {
        key: np.random.default_rng(np.random.SeedSequence(key)).standard_normal(4)
        for key in reversed(component_keys)
    }
    assert forward.keys() == reverse.keys()
    assert all(np.array_equal(forward[key], reverse[key]) for key in forward)
    with pytest.raises(ValueError, match="outside its schedule"):
        RUNNER.method_seed_components(
            config,
            method_id="ES_MDA",
            cohort="DEVELOPMENT",
            reference_ordinal=0,
            issue_time_seconds=2100,
            purpose="SMC_MOVE_PROPOSAL",
            stage_index=0,
        )
    with pytest.raises(ValueError, match="outside its schedule"):
        RUNNER.method_seed_components(
            config,
            method_id="RESAMPLE_MOVE_SMC",
            cohort="DEVELOPMENT",
            reference_ordinal=0,
            issue_time_seconds=2100,
            purpose="SMC_REPORTING_RESAMPLE",
            stage_index=1,
        )


def test_es_mda_update_uses_only_packet_values_and_preserves_unit_cube() -> None:
    bank = RUNNER.rank_one_latin_hypercube(
        ensemble_size=512, multipliers=(1, 173, 311), stratum_offset=0.5
    )
    packet = RUNNER.AssimilationPacket("SUPPLY_LOSS", 2100, (7,), (9.0,))
    predictions = 10.0 * bank[:, :1]
    updated = RUNNER.es_mda_update(
        bank,
        predictions,
        packet,
        inflation_factor=0.1,
        rng=np.random.default_rng(1234),
    )
    assert updated.shape == bank.shape
    assert np.all((updated >= 0.0) & (updated <= 1.0))
    assert np.mean(updated[:, 0]) > np.mean(bank[:, 0])
    diagnostics = RUNNER.ensemble_spread_diagnostics(updated)
    assert diagnostics["unique_parameter_count_rounded_12"] > 500
    forbidden_names = {"truth", "reference", "future", "missing"}
    assert forbidden_names.isdisjoint(inspect.signature(RUNNER.es_mda_update).parameters)


def test_es_mda_driver_uses_incremental_packet_and_exact_request_schedule() -> None:
    config, reference, bundle, prior, records = _fake_method_inputs()
    result = RUNNER.run_es_mda_method(
        config,
        reference,
        bundle,
        prior,
        records,
        _fake_trajectory_record,
    )
    assert result["budget"]["request_count"] == 4096
    assert result["budget"]["phase_request_count"] == {
        "ISSUE_2100_INFERENCE": 1536,
        "ISSUE_2100_PREDICTION": 512,
        "ISSUE_2700_INFERENCE": 1536,
        "ISSUE_2700_PREDICTION": 512,
    }
    assert result["issues"]["2100"].parameters.shape == (512, 3)
    assert result["issues"]["2700"].predictions.shape == (512, 40, 3)
    assert not np.array_equal(
        result["issues"]["2100"].parameters,
        result["issues"]["2700"].parameters,
    )


def test_four_dvar_driver_saturates_cap_and_preserves_path_warm_starts() -> None:
    config, reference, bundle, prior, records = _fake_method_inputs()
    starts: list[np.ndarray] = []
    keyword_rows: list[dict] = []
    centre = np.asarray([0.5, 0.5, 0.5])

    def capped_optimizer(fun, x0, **kwargs):
        starts.append(np.asarray(x0, dtype=np.float64).copy())
        keyword_rows.append(copy.deepcopy(kwargs))
        fun(centre)
        for index in range(22):
            offset = 0.001 * ((index % 3) + 1)
            fun(np.clip(centre + offset, 0.0, 1.0))
        fun(centre)  # The wrapper raises before a 24th evaluation.

    result = RUNNER.run_four_dvar_method(
        config,
        reference,
        bundle,
        prior,
        records,
        _fake_trajectory_record,
        optimizer=capped_optimizer,
    )
    assert result["budget"]["request_count"] == 4006
    assert np.allclose(np.stack(starts[:64]), prior[np.arange(0, 512, 8)])
    assert np.allclose(np.stack(starts[64:]), centre)
    assert all(row["method"] == "L-BFGS-B" for row in keyword_rows)
    assert all(row["jac"] == "2-point" for row in keyword_rows)
    assert all(row["bounds"] == ((0.0, 1.0),) * 3 for row in keyword_rows)
    assert all(row["options"]["finite_diff_rel_step"] == 1e-4 for row in keyword_rows)
    assert result["issues"]["2100"].diagnostics[
        "path_objective_call_counts"
    ] == [23] * 64
    assert result["issues"]["2700"].predictions.shape == (512, 40, 3)


def test_four_dvar_driver_allows_meaningful_early_convergence_below_cap() -> None:
    config, reference, bundle, prior, records = _fake_method_inputs()
    centre = np.asarray([0.5, 0.5, 0.5])

    def converged_optimizer(fun, _x0, **_kwargs):
        fun(centre)

    result = RUNNER.run_four_dvar_method(
        config,
        reference,
        bundle,
        prior,
        records,
        _fake_trajectory_record,
        optimizer=converged_optimizer,
    )
    assert result["budget"]["request_count"] == 2 * (64 + 19 + 512)
    assert result["budget"]["request_count"] < 4006
    assert result["issues"]["2100"].diagnostics[
        "path_objective_call_counts"
    ] == [1] * 64


def test_smc_driver_uses_full_schedule_and_reporting_copy_is_separate() -> None:
    config, reference, bundle, prior, records = _fake_method_inputs()
    result = RUNNER.run_smc_method(
        config,
        reference,
        bundle,
        prior,
        records,
        _fake_trajectory_record,
    )
    assert result["budget"]["request_count"] == 4096
    assert result["budget"]["phase_request_count"] == {
        "ISSUE_2100_MOVE": 1536,
        "ISSUE_2100_PREDICTION": 512,
        "ISSUE_2700_MOVE": 1536,
        "ISSUE_2700_PREDICTION": 512,
    }
    for issue in ("2100", "2700"):
        posterior = result["issues"][issue]
        assert posterior.parameters.shape == (512, 3)
        assert posterior.predictions.shape == (512, 40, 3)
        assert posterior.diagnostics["final_beta"] == pytest.approx(1.0)
        assert len(posterior.diagnostics["stage_diagnostics"]) == 3

    calls = RUNNER.ForwardCallBudget(
        _fake_trajectory_record,
        total_cap=2048,
        phase_caps={"ISSUE_2100_MOVE": 1536, "ISSUE_2100_PREDICTION": 512},
        initial_cache=RUNNER.prior_trajectory_cache(prior, records),
    )
    prior_predictions = np.stack([record.observations for record in records])
    likelihood = RUNNER._packet_log_likelihoods(
        prior_predictions, bundle.full_packets[2100]
    )
    posterior, state = RUNNER._run_smc_issue(
        config,
        reference,
        bundle,
        calls,
        issue_time_seconds=2100,
        particles=prior,
        weights=np.full(512, 1.0 / 512.0),
        trajectories=prior_predictions,
        log_likelihood_2100=likelihood,
    )
    state_before = state.particles.copy()
    posterior.parameters[0, 0] = 999.0
    assert np.array_equal(state.particles, state_before)
    assert not np.shares_memory(posterior.parameters, state.particles)


def test_forward_budget_counts_requests_cache_hits_and_4dvar_visible_objective() -> None:
    calls_made: list[tuple[float, ...]] = []

    def evaluate(point: np.ndarray) -> RUNNER.TrajectoryRecord:
        calls_made.append(tuple(float(value) for value in point))
        result = np.zeros((40, 3), dtype=np.float64)
        result.reshape(-1)[5] = point[0] * 10.0
        result.reshape(-1)[119] = 1_000_000.0  # Hidden and irrelevant.
        return RUNNER.TrajectoryRecord(
            result,
            {"hard_violation_count": 0},
            {"solver_steps": 3600, "link_steps": 18000},
            True,
        )

    budget = RUNNER.ForwardCallBudget(
        evaluate, total_cap=3, phase_caps={"ISSUE_2100_INFERENCE": 2, "ISSUE_2100_PREDICTION": 1}
    )
    point = np.asarray([0.4, 0.5, 0.6])
    packet = RUNNER.AssimilationPacket(
        "SUPPLY_LOSS",
        2100,
        (5,),
        tuple(float(value) for value in RUNNER.anscombe_transform([4.0])),
    )
    assert RUNNER.four_dvar_negative_log_likelihood(
        point, packet, budget, phase="ISSUE_2100_INFERENCE"
    ) == pytest.approx(0.0)
    assert RUNNER.four_dvar_negative_log_likelihood(
        point, packet, budget, phase="ISSUE_2100_INFERENCE"
    ) == pytest.approx(0.0)
    _ = budget.evaluate([0.1, 0.2, 0.3], phase="ISSUE_2100_PREDICTION")
    summary = budget.summary()
    assert summary["request_count"] == 3
    assert summary["actual_solver_run_count"] == 2
    assert summary["cache_hit_count"] == 1
    assert summary["solver_completion_count"] == 2
    assert summary["solver_failure_count"] == 0
    assert summary["solver_steps"] == 7200
    assert summary["link_steps"] == 36000
    assert len(calls_made) == 2
    with pytest.raises(RUNNER.ForwardBudgetExceeded, match="total"):
        budget.evaluate(point, phase="ISSUE_2100_PREDICTION")


def test_forward_budget_uses_read_only_prior_cache_and_counts_failed_attempts() -> None:
    point = np.asarray([0.4, 0.5, 0.6])
    key = RUNNER.ForwardCallBudget._key(point)
    prior = RUNNER.TrajectoryRecord(
        np.zeros((40, 3), dtype=np.float64),
        {"hard_violation_count": 0},
        {"solver_steps": 3600, "link_steps": 18000},
        True,
    )
    calls = 0

    def should_not_run(_point: np.ndarray) -> RUNNER.TrajectoryRecord:
        nonlocal calls
        calls += 1
        raise AssertionError("the shared prior cache was not used")

    cached = RUNNER.ForwardCallBudget(
        should_not_run,
        total_cap=1,
        phase_caps={"PHASE": 1},
        initial_cache={key: prior},
    )
    assert np.array_equal(cached.evaluate(point, phase="PHASE"), prior.observations)
    assert calls == 0
    assert cached.summary()["initial_cache_hit_count"] == 1
    assert cached.summary()["solver_attempt_count"] == 0

    def fail(_point: np.ndarray) -> RUNNER.TrajectoryRecord:
        raise RUNNER.PhysicalInvalidity(
            "synthetic physical failure",
            budget={"solver_steps": 3600, "link_steps": 18000},
        )

    failed = RUNNER.ForwardCallBudget(
        fail, total_cap=1, phase_caps={"PHASE": 1}
    )
    with pytest.raises(RUNNER.PhysicalInvalidity, match="synthetic"):
        failed.evaluate(point, phase="PHASE")
    failure_summary = failed.summary()
    assert failure_summary["solver_attempt_count"] == 1
    assert failure_summary["solver_completion_count"] == 0
    assert failure_summary["solver_failure_count"] == 1
    assert failure_summary["physical_invalidity_count"] == 1
    assert failure_summary["solver_steps"] == 3600
    assert failure_summary["link_steps"] == 18000


def test_forward_budget_keeps_adaptive_caches_private_across_methods() -> None:
    prior_point = np.asarray([0.1, 0.2, 0.3])
    adaptive_point = np.asarray([0.4, 0.5, 0.6])
    prior_record = _fake_trajectory_record(prior_point)
    shared = {RUNNER.ForwardCallBudget._key(prior_point): prior_record}
    shared_before = copy.deepcopy(shared)
    calls = {"A": 0, "B": 0}

    def evaluator(label: str):
        def run(point: np.ndarray):
            calls[label] += 1
            return _fake_trajectory_record(point)

        return run

    budget_a = RUNNER.ForwardCallBudget(
        evaluator("A"), total_cap=3, phase_caps={"PHASE": 3}, initial_cache=shared
    )
    budget_b = RUNNER.ForwardCallBudget(
        evaluator("B"), total_cap=2, phase_caps={"PHASE": 2}, initial_cache=shared
    )
    budget_a.evaluate(prior_point, phase="PHASE")
    budget_b.evaluate(prior_point, phase="PHASE")
    budget_a.evaluate(adaptive_point, phase="PHASE")
    budget_a.evaluate(adaptive_point, phase="PHASE")
    budget_b.evaluate(adaptive_point, phase="PHASE")
    assert calls == {"A": 1, "B": 1}
    assert shared.keys() == shared_before.keys()
    assert shared[RUNNER.ForwardCallBudget._key(prior_point)] is prior_record
    assert budget_a.summary()["adaptive_cache_hit_count"] == 1
    assert budget_b.summary()["adaptive_cache_hit_count"] == 0


def test_ctm_physical_invalidity_preserves_completed_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    adapter = object.__new__(RUNNER.ServerPhysicsAdapter)
    adapter.config = config
    adapter.validated = RUNNER._validate_contract(copy.deepcopy(config))
    budget = {"solver_steps": 14_400, "ctm_cell_updates": 5_760_000}

    def fake_ctm(*_args, **_kwargs):
        return np.zeros((40, 3), dtype=np.float64), {
            "method": "GODUNOV_CTM",
            "cell_width_m": 6.25,
            "budget": budget,
        }

    monkeypatch.setattr(
        RUNNER.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", fake_ctm
    )
    monkeypatch.setattr(RUNNER.BASE, "_physical_valid", lambda *_args: False)
    with pytest.raises(RUNNER.PhysicalInvalidity, match="physical validity") as captured:
        adapter.ctm_reference("SUPPLY_LOSS", [0.2, 0.3, 0.4])
    assert captured.value.budget == budget

    ltm_budget = {
        "solver_steps": 3_600,
        "link_steps": 18_000,
        "sending_and_receiving_evaluations": 36_000,
        "internal_node_steps": 7_200,
        "external_boundary_steps": 14_400,
    }

    def fake_ltm(*_args, **_kwargs):
        invalid = np.zeros((40, 3), dtype=np.float64)
        invalid[0, 0] = np.nan
        return invalid, {"hard_violation_count": 0}, ltm_budget

    monkeypatch.setattr(RUNNER.BASE, "_execute_ltm", fake_ltm)
    with pytest.raises(RUNNER.PhysicalInvalidity, match="interval counts") as captured:
        adapter.exact_ltm_record("SUPPLY_LOSS", [0.2, 0.3, 0.4])
    assert captured.value.budget == ltm_budget


def test_parallel_failure_aggregation_keeps_completed_work_and_any_physical_flag() -> None:
    technical = RUNNER.ReferenceExecutionFailure(
        "RG01-SUPPLY_LOSS",
        "RuntimeError",
        "synthetic technical failure",
        physical=False,
        budget={"solver_steps": 100},
    )
    physical = RUNNER.ReferenceExecutionFailure(
        "RG01-FLOW_EQUIVALENT_DEMAND_CONTRACTION",
        "PhysicalInvalidity",
        "synthetic physical failure",
        physical=True,
        budget={"solver_steps": 200, "link_steps": 1000},
        partial_accounting={
            "reference_id": "RG01-FLOW_EQUIVALENT_DEMAND_CONTRACTION",
            "ctm_budget": {"solver_steps": 14_400},
        },
    )
    aggregated = RUNNER._aggregate_reference_batch_failure(
        {0: technical, 1: physical},
        [None, None],
        {
            "accounting": {
                "ltm_run_count": 1024,
                "budget_totals": {"solver_steps": 3_686_400},
            }
        },
    )
    assert aggregated.physical is True
    assert aggregated.error_type == "MULTIPLE_REFERENCE_FAILURES"
    assert aggregated.budget == {"link_steps": 1000, "solver_steps": 300}
    assert len(aggregated.failures) == 2
    assert aggregated.partial_accounting["accounting_complete"] is False
    assert aggregated.partial_accounting["shared_prior"]["ltm_run_count"] == 1024
    assert aggregated.partial_accounting["failed_reference_count"] == 2
    assert aggregated.partial_accounting["failed_reference_partial_accounting"][1][
        "ctm_budget"
    ] == {"solver_steps": 14_400}
    assert aggregated.partial_accounting["known_failed_call_budget_totals"] == {
        "link_steps": 1000,
        "solver_steps": 300,
    }


def test_process_failure_and_cli_keep_failure_evidence_compact(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class NoopPhysics:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

    failure_budget = {"solver_steps": 14_400, "ctm_cell_updates": 5_760_000}

    def fail_reference(*_args, **kwargs):
        kwargs["progress_sink"].update(
            {
                "reference_id": "RG01-SUPPLY_LOSS",
                "ctm_budget": {"solver_steps": 14_400},
            }
        )
        raise RUNNER.PhysicalInvalidity("synthetic CTM invalidity", budget=failure_budget)

    monkeypatch.setattr(RUNNER, "ServerPhysicsAdapter", NoopPhysics)
    monkeypatch.setattr(RUNNER, "run_reference_study", fail_reference)
    outcome = RUNNER._run_reference_process_task(
        {
            "config": {},
            "reference": {"reference_id": "RG01-SUPPLY_LOSS"},
            "prior_bank": {},
            "server_execution_ack": RUNNER.SERVER_EXECUTION_ACK,
        }
    )
    assert outcome["physical"] is True
    assert outcome["budget"] == failure_budget
    assert outcome["partial_accounting"]["ctm_budget"] == {
        "solver_steps": 14_400
    }

    config = _config()
    status = config["run_statuses"]["development_negative_validation_not_run"]
    monkeypatch.setattr(
        RUNNER,
        "run_experiment",
        lambda *_args, **_kwargs: {"status": status, "large_internal_result": [0] * 1000},
    )
    output_dir = Path("unused-rplus-output")
    code = RUNNER.main(
        [
            "--config",
            str(CONFIG_PATH),
            "--output-dir",
            str(output_dir),
            "--source-commit",
            "test-commit",
            "--server-execution-ack",
            RUNNER.SERVER_EXECUTION_ACK,
        ]
    )
    printed = json.loads(capsys.readouterr().out)
    assert code == 0
    assert printed == {
        "output_dir": str(output_dir),
        "status": status,
        "summary_path": str(output_dir / "run-summary.json"),
    }


def test_common_prior_failure_retains_only_completed_prior_accounting() -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    calls = 0

    class FailingPriorPhysics:
        def exact_ltm_record(self, _mechanism: str, point) -> object:
            nonlocal calls
            calls += 1
            if calls == 3:
                raise RUNNER.PhysicalInvalidity(
                    "synthetic prior failure",
                    budget={"solver_steps": 3600, "link_steps": 18000},
                )
            return _fake_trajectory_record(np.asarray(point, dtype=np.float64))

    progress: dict = {}
    with pytest.raises(RUNNER.PhysicalInvalidity, match="prior failure") as captured:
        RUNNER.build_common_prior_bank(
            validated, FailingPriorPhysics(), progress_sink=progress
        )
    assert captured.value.budget == {"solver_steps": 3600, "link_steps": 18000}
    assert progress == {
        "ltm_run_count": 2,
        "budget_totals": {
            "solver_steps": 7200,
            "link_steps": 36000,
            "sending_and_receiving_evaluations": 72000,
            "internal_node_steps": 14400,
            "external_boundary_steps": 28800,
        },
    }


def test_core_publishes_partial_prior_accounting_before_reraising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    validated = RUNNER._validate_contract(copy.deepcopy(config))
    calls = 0

    class FailingPriorPhysics:
        def exact_ltm_record(self, _mechanism: str, point) -> object:
            nonlocal calls
            calls += 1
            if calls == 3:
                raise RUNNER.PhysicalInvalidity(
                    "synthetic core prior failure",
                    budget={"solver_steps": 3600, "link_steps": 18000},
                )
            return _fake_trajectory_record(np.asarray(point, dtype=np.float64))

    monkeypatch.setattr(RUNNER, "_admit_parent_evidence", lambda _config: {})
    progress: dict = {}
    with pytest.raises(RUNNER.PhysicalInvalidity, match="core prior failure"):
        RUNNER._run_experiment_core(
            config,
            validated,
            FailingPriorPhysics(),
            batch_runner=lambda _references, _prior: pytest.fail(
                "a failed common prior must not reach a reference batch"
            ),
            event_sink=lambda _event, _fields: None,
            progress_sink=progress,
        )
    assert progress["shared_prior"]["ltm_run_count"] == 2
    assert progress["shared_prior"]["budget_totals"]["solver_steps"] == 7200
    assert progress["development_completed_reference_accounting"] is None


def test_four_dvar_cap_hessian_mode_order_and_truncated_draws() -> None:
    calls: list[np.ndarray] = []
    precision = np.asarray(
        [[4.0, 0.5, 0.0], [0.5, 3.0, 0.25], [0.0, 0.25, 2.0]]
    )
    centre = np.asarray([0.4, 0.5, 0.6])

    def quadratic(point: np.ndarray) -> float:
        calls.append(point.copy())
        difference = point - centre
        return 0.5 * float(difference @ precision @ difference)

    hessian = RUNNER.central_difference_hessian_3d(quadratic, centre, step=0.01)
    assert len(calls) == 19
    assert np.allclose(hessian, precision, rtol=0.0, atol=1e-11)
    covariance = RUNNER.strict_laplace_covariance(hessian)
    assert np.allclose(covariance, np.linalg.inv(precision))
    with pytest.raises(RUNNER.MethodFailure, match="interior"):
        RUNNER.central_difference_hessian_3d(quadratic, [0.009, 0.5, 0.5], step=0.01)
    with pytest.raises(RUNNER.MethodFailure, match="positive definite"):
        RUNNER.strict_laplace_covariance(np.diag([1.0, 1.0, -1.0]))

    chosen = RUNNER.select_four_dvar_mode(
        [
            {"objective": 1.0, "normalized": [0.2, 0.3, 0.4], "start_index": 8},
            {"objective": 1.0, "normalized": [0.2, 0.3, 0.4], "start_index": 0},
            {"objective": 1.0, "normalized": [0.2, 0.2, 0.9], "start_index": 16},
        ]
    )
    assert chosen["start_index"] == 16
    draws = RUNNER.rejection_truncated_gaussian(
        centre,
        0.001 * np.eye(3),
        draw_count=512,
        proposal_cap=1_000_000,
        rng=np.random.default_rng(10),
    )
    assert draws.parameters.shape == (512, 3)
    assert draws.proposal_count >= 512
    assert np.all((draws.parameters >= 0.0) & (draws.parameters <= 1.0))

    capped = RUNNER.CappedObjective(lambda value: float(np.sum(value)), call_cap=23)
    _ = capped([0.2, 0.2, 0.2])
    _ = capped([0.1, 0.3, 0.2])
    _ = capped([0.1, 0.2, 0.3])
    for _ in range(20):
        _ = capped([0.4, 0.4, 0.4])
    best_point, best_value = capped.best_evaluated()
    assert np.array_equal(best_point, np.asarray([0.1, 0.2, 0.3]))
    assert best_value == pytest.approx(0.6)
    with pytest.raises(RUNNER.ObjectiveCallCapReached, match="hard objective-call cap"):
        capped([0.1, 0.2, 0.3])


def test_smc_ess_tempering_resampling_covariance_and_move() -> None:
    uniform = np.full(4, 0.25)
    assert RUNNER.effective_sample_size(uniform) == pytest.approx(4.0)
    log_weights = np.log(uniform)
    assert np.allclose(RUNNER.normalized_weights_from_log(log_weights), uniform)
    ancestors = RUNNER.systematic_resample(
        np.asarray([0.0, 0.0, 1.0, 0.0]), np.random.default_rng(2)
    )
    assert np.array_equal(ancestors, np.full(4, 2))

    full_increment = RUNNER.largest_tempering_increment(
        log_weights,
        np.zeros(4),
        current_beta=0.0,
        target_ess_fraction=0.8,
    )
    assert full_increment == pytest.approx(1.0)
    partial = RUNNER.largest_tempering_increment(
        log_weights,
        np.asarray([0.0, -10.0, -10.0, -10.0]),
        current_beta=0.0,
        target_ess_fraction=0.8,
    )
    assert 0.0 < partial < 1.0

    # Consecutive bridges target CESS, not the already-depleted absolute ESS.
    # Therefore the second bridge remains a strictly positive move in beta.
    many_log_weights = np.full(512, -np.log(512.0))
    log_likelihood = np.linspace(-30.0, 0.0, 512)
    first_increment = RUNNER.largest_tempering_increment(
        many_log_weights,
        log_likelihood,
        current_beta=0.0,
        target_ess_fraction=0.8,
    )
    first_weights = RUNNER.normalized_weights_from_log(
        many_log_weights + first_increment * log_likelihood
    )
    assert RUNNER.conditional_effective_sample_size(
        np.full(512, 1.0 / 512.0),
        log_likelihood,
        delta_beta=first_increment,
    ) == pytest.approx(0.8 * 512, rel=1e-9)
    second_increment = RUNNER.largest_tempering_increment(
        np.log(first_weights),
        log_likelihood,
        current_beta=first_increment,
        target_ess_fraction=0.8,
    )
    assert 0.0 < first_increment < 1.0
    assert 0.0 < second_increment < 1.0 - first_increment
    assert first_increment + second_increment > first_increment

    particles = np.asarray(
        [[0.1, 0.2, 0.3], [0.3, 0.4, 0.5], [0.5, 0.6, 0.7], [0.7, 0.8, 0.9]]
    )
    covariance = RUNNER.weighted_particle_covariance(particles, uniform)
    proposal_covariance = RUNNER.smc_proposal_covariance(particles, uniform)
    assert np.any(np.abs(covariance - np.diag(np.diag(covariance))) > 0.0)
    assert np.array_equal(proposal_covariance, np.diag(np.diag(proposal_covariance)))
    assert np.allclose(
        np.diag(proposal_covariance), (2.38**2 / 3.0) * np.diag(covariance)
    )
    boundary_particles = np.asarray(
        [[0.001, 0.002, 0.003], [0.999, 0.998, 0.997], [0.01, 0.99, 0.02], [0.99, 0.01, 0.98]]
    )
    boundary_covariance = RUNNER.smc_proposal_covariance(boundary_particles, uniform)
    moved, targets, accepted = RUNNER.reflected_random_walk_metropolis(
        boundary_particles,
        np.zeros(4),
        lambda _: 0.0,
        covariance=boundary_covariance,
        proposal_rng=np.random.default_rng(3),
        acceptance_rng=np.random.default_rng(5),
    )
    assert np.all((moved >= 0.0) & (moved <= 1.0))
    assert not np.allclose(moved, boundary_particles)
    assert np.allclose(targets, 0.0)
    assert np.all(accepted)

    sequential_particles = np.tile(particles, (128, 1))
    sequential_weights = np.linspace(1.0, 2.0, 512)
    sequential_weights /= np.sum(sequential_weights)
    particles_before = sequential_particles.copy()
    weights_before = sequential_weights.copy()
    reporting = RUNNER.systematic_reporting_draws(
        sequential_particles,
        sequential_weights,
        draw_count=512,
        rng=np.random.default_rng(4),
    )
    assert reporting.parameters.shape == (512, 3)
    assert np.allclose(reporting.equal_weights, 1.0 / 512.0)
    assert np.array_equal(sequential_particles, particles_before)
    assert np.array_equal(sequential_weights, weights_before)


def test_contract_preflight_and_local_server_guard_never_call_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("traffic evolution is forbidden in algorithm tests")

    monkeypatch.setattr(RUNNER.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden)
    monkeypatch.setattr(RUNNER.BASE, "_execute_ltm", forbidden)
    result = RUNNER.contract_preflight(_config())
    assert result == {
        "status": "ZERO_TRAFFIC_CONTRACT_PREFLIGHT_PASSED",
        "experiment_id": "T1-PROBABILISTIC-RPLUS-RG5-RW8-v0.1",
        "prior_member_count": 512,
        "development_reference_count": 10,
        "validation_reference_count": 16,
        "traffic_evolution_performed": False,
    }
    validated = RUNNER._validate_contract(copy.deepcopy(_config()))
    for cohort_key in ("development_references", "validation_references"):
        for reference in validated[cohort_key]:
            assert reference["analysis_cohort"] in {"DEVELOPMENT", "VALIDATION"}
            assert len(reference["truth_normalized"]) == 3
            assert all(0.0 <= value <= 1.0 for value in reference["truth_normalized"])

    monkeypatch.setattr(RUNNER.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="server OS"):
        RUNNER.ServerPhysicsAdapter(
            _config(), server_execution_ack=RUNNER.SERVER_EXECUTION_ACK
        )


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("methods", 1, "starts_are_fixed_subset_of_common_prior"), False),
        (("methods", 1, "parameter_bounds"), "BROKEN"),
        (("physics", "duration_seconds"), 3599),
        (("physics", "link_count"), 6),
        (("physics", "normalized_parameter_bounds"), [[0.0, 0.9]] * 3),
        (("estimands", "coverage_aggregation"), "BROKEN"),
        (
            (
                "estimands",
                "semantic_components",
                2,
                "target_times_by_issue_and_mechanism",
                "2700",
                "SUPPLY_LOSS",
            ),
            [2700, 3000, 3300],
        ),
    ],
)
def test_contract_preflight_rejects_physics_and_four_dvar_drift(
    path: tuple[object, ...], replacement: object
) -> None:
    config = copy.deepcopy(_config())
    target: object = config
    for key in path[:-1]:
        target = target[key]  # type: ignore[index]
    target[path[-1]] = replacement  # type: ignore[index]
    with pytest.raises(ValueError):
        RUNNER.contract_preflight(config)
