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


def test_forward_budget_counts_requests_cache_hits_and_4dvar_visible_objective() -> None:
    calls_made: list[tuple[float, ...]] = []

    def evaluate(point: np.ndarray) -> np.ndarray:
        calls_made.append(tuple(float(value) for value in point))
        result = np.zeros((40, 3), dtype=np.float64)
        result.reshape(-1)[5] = point[0] * 10.0
        result.reshape(-1)[119] = 1_000_000.0  # Hidden and irrelevant.
        return result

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
    assert len(calls_made) == 2
    with pytest.raises(RUNNER.ForwardBudgetExceeded, match="total"):
        budget.evaluate(point, phase="ISSUE_2100_PREDICTION")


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
