from __future__ import annotations

from pathlib import Path

import pytest

from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    load_fixed_vertical_slice,
    training_point_evaluation_budget,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG_V01 = ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.1.json"
CONFIG_V02 = ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.2.json"


def test_v02_changes_only_fixed_physics_coverage_and_new_scenarios() -> None:
    old = load_fixed_vertical_slice(CONFIG_V01)
    revised = load_fixed_vertical_slice(CONFIG_V02)

    for key in (
        "problem",
        "methods",
        "shared_model",
        "shared_optimization",
        "loss_weights",
        "strong_form_definition",
        "weak_entropy_definition",
        "reference",
        "evaluation",
        "cost_accounting",
        "output_policy",
    ):
        assert revised.document[key] == old.document[key]

    old_sampling = old.document["shared_sampling"]
    new_sampling = revised.document["shared_sampling"]
    unchanged_sampling = set(old_sampling) - {
        "strong_form_interior_points",
        "weak_control_volumes",
    }
    for key in unchanged_sampling:
        assert new_sampling[key] == old_sampling[key]
    assert old_sampling["strong_form_interior_points"] == 1024
    assert old_sampling["weak_control_volumes"] == 64
    assert new_sampling["strong_form_interior_points"] == 4096
    assert new_sampling["weak_control_volumes"] == 256

    old_identities = {
        (item.scenario_id, item.left_density, item.right_density, item.discontinuity, item.seed)
        for item in old.scenarios
    }
    new_identities = {
        (item.scenario_id, item.left_density, item.right_density, item.discontinuity, item.seed)
        for item in revised.scenarios
    }
    old_parameters = {
        (item.left_density, item.right_density, item.discontinuity) for item in old.scenarios
    }
    new_parameters = {
        (item.left_density, item.right_density, item.discontinuity)
        for item in revised.scenarios
    }
    assert old_identities.isdisjoint(new_identities)
    assert old_parameters.isdisjoint(new_parameters)
    assert {item.scenario_id for item in old.scenarios}.isdisjoint(
        item.scenario_id for item in revised.scenarios
    )
    assert {item.seed for item in old.scenarios}.isdisjoint(
        item.seed for item in revised.scenarios
    )


def test_v02_cohort_balances_shock_direction_speed_and_jump() -> None:
    spec = load_fixed_vertical_slice(CONFIG_V02)
    factors = set()
    for scenario in spec.scenarios:
        problem = scenario.problem(spec.fd)
        jump = scenario.right_density - scenario.left_density
        speed = problem.shock_speed
        factors.add(
            (
                "positive" if speed > 0.0 else "negative",
                "fast" if abs(speed) > 0.2 else "slow",
                round(jump, 2),
            )
        )
        assert problem.wave_type == "shock"
        assert 0.0 < problem.shock_position(spec.final_time) < spec.domain_length

    assert len(spec.scenarios) == 8
    assert factors == {
        (direction, magnitude, jump)
        for direction in ("positive", "negative")
        for magnitude in ("fast", "slow")
        for jump in (0.28, 0.48)
    }
    assert sorted(problem.shock_speed for problem in [
        scenario.problem(spec.fd) for scenario in spec.scenarios
    ]) == pytest.approx([-0.4, -0.4, -0.08, -0.08, 0.08, 0.08, 0.4, 0.4])


def test_v02_real_training_budget_is_fixed_and_method_equal() -> None:
    spec = load_fixed_vertical_slice(CONFIG_V02)
    budget = training_point_evaluation_budget(spec)

    assert budget == {
        "initial_condition_per_step": 512,
        "boundary_per_step": 256,
        "physics_per_step_per_method": 4096,
        "total_per_step_per_method": 4864,
        "optimizer_steps_per_method_scenario": 4096,
        "total_per_method_scenario": 19_922_944,
        "total_all_scenarios_and_methods": 318_767_104,
    }
    assert spec.document["claim_boundary"]["gp1_decision_authorized"] is False
    assert spec.document["claim_boundary"]["publication_claim_authorized"] is False
