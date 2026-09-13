from __future__ import annotations

import json
import os
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    HIGHEST_RESULT_STATUS,
    METHOD_IDS,
    VerticalSliceContractError,
    build_execution_plan,
    control_volume_mass_residuals_from_faces,
    gauss_legendre_unit,
    kruzkov_entropy_supremum_from_faces,
    load_fixed_vertical_slice,
    shock_position_from_cell_averages,
    training_point_evaluation_budget,
)
from scripts.run_pinn_moving_shock_vertical_slice_v01 import SERVER_ACK, _require_server


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.1.json"


def test_fixed_scenarios_are_strict_moving_shocks_inside_the_road() -> None:
    spec = load_fixed_vertical_slice(CONFIG)

    assert len(spec.scenarios) == 8
    assert [scenario.scenario_id for scenario in spec.scenarios] == [
        "MS01",
        "MS02",
        "MS03",
        "MS04",
        "MS05",
        "MS06",
        "MS07",
        "MS08",
    ]
    for scenario in spec.scenarios:
        problem = scenario.problem(spec.fd)
        assert scenario.left_density < spec.fd.critical_density < scenario.right_density
        assert problem.wave_type == "shock"
        assert problem.shock_speed != pytest.approx(0.0, abs=1e-12)
        assert 0.0 < problem.shock_position(spec.final_time) < spec.domain_length

    canonical = spec.scenarios[0].problem(spec.fd)
    assert canonical.shock_speed == pytest.approx(-1.0 / 6.0)
    assert canonical.shock_position(spec.final_time) == pytest.approx(0.56)


def test_pair_has_equal_model_evaluation_budget_and_non_authorizing_scope() -> None:
    spec = load_fixed_vertical_slice(CONFIG)
    budget = training_point_evaluation_budget(spec)
    plan = build_execution_plan(spec, source_revision="test-revision", device="cuda:0")

    assert plan["method_ids"] == list(METHOD_IDS)
    assert budget["physics_per_step_per_method"] == 1024
    assert budget["total_per_step_per_method"] == 1792
    assert budget["optimizer_steps_per_method_scenario"] == 4096
    assert budget["total_all_scenarios_and_methods"] == 117_440_512
    assert plan["highest_permitted_result_status"] == HIGHEST_RESULT_STATUS
    assert plan["gp1_decision_authorized"] is False
    assert plan["fifteen_percent_threshold_applies"] is False
    assert spec.document["output_policy"] == {
        "allowed_files": ["run-summary.json", "run.log"],
        "save_checkpoints": False,
        "save_field_trajectories": False,
        "save_training_history": False,
    }


def test_runner_rejects_missing_prelaunch_cuda_determinism_environment() -> None:
    args = Namespace(server_execution_ack=SERVER_ACK)

    with (
        patch(
            "scripts.run_pinn_moving_shock_vertical_slice_v01.platform.system",
            return_value="Linux",
        ),
        patch.dict(os.environ, {}, clear=True),
        pytest.raises(RuntimeError, match="must be set before Python starts"),
    ):
        _require_server(args)


def test_constant_state_has_zero_control_volume_and_entropy_residual() -> None:
    spec = load_fixed_vertical_slice(CONFIG)
    _, weights = gauss_legendre_unit(4)
    face = np.full((3, 4), 0.2, dtype=np.float64)

    mass = control_volume_mass_residuals_from_faces(
        rho_bottom=face,
        rho_top=face,
        rho_left=face,
        rho_right=face,
        quadrature_weights=weights,
        widths=0.1,
        heights=0.02,
        fd=spec.fd,
    )
    entropy = kruzkov_entropy_supremum_from_faces(
        rho_bottom=face,
        rho_top=face,
        rho_left=face,
        rho_right=face,
        quadrature_weights=weights,
        widths=0.1,
        heights=0.02,
        fd=spec.fd,
    )

    np.testing.assert_array_equal(mass, np.zeros(3))
    np.testing.assert_array_equal(entropy, np.zeros(3))


def test_unbalanced_uniform_time_jump_is_detected_without_training() -> None:
    spec = load_fixed_vertical_slice(CONFIG)
    _, weights = gauss_legendre_unit(4)
    bottom = np.full((2, 4), 0.2, dtype=np.float64)
    top = np.full((2, 4), 0.4, dtype=np.float64)
    side = np.full((2, 4), 0.2, dtype=np.float64)

    mass = control_volume_mass_residuals_from_faces(
        rho_bottom=bottom,
        rho_top=top,
        rho_left=side,
        rho_right=side,
        quadrature_weights=weights,
        widths=0.1,
        heights=0.02,
        fd=spec.fd,
    )
    entropy = kruzkov_entropy_supremum_from_faces(
        rho_bottom=bottom,
        rho_top=top,
        rho_left=side,
        rho_right=side,
        quadrature_weights=weights,
        widths=0.1,
        heights=0.02,
        fd=spec.fd,
    )

    assert np.all(mass > 0.0)
    assert np.all(entropy > 0.0)


def test_shock_location_requires_one_resolved_mid_density_crossing() -> None:
    edges = np.linspace(0.0, 1.0, 5)
    location = shock_position_from_cell_averages(
        [0.2, 0.2, 0.8, 0.8],
        edges,
        left_density=0.2,
        right_density=0.8,
        minimum_resolved_jump_fraction=0.5,
    )
    tiny_oscillation = shock_position_from_cell_averages(
        [0.5, 0.5 + 1e-15, 0.5, 0.5],
        edges,
        left_density=0.2,
        right_density=0.8,
        minimum_resolved_jump_fraction=0.5,
    )
    repeated_crossing = shock_position_from_cell_averages(
        [0.2, 0.8, 0.2, 0.8],
        edges,
        left_density=0.2,
        right_density=0.8,
        minimum_resolved_jump_fraction=0.5,
    )

    assert location == pytest.approx(0.5)
    assert tiny_oscillation is None
    assert repeated_crossing is None


def test_contract_rejects_unequal_physics_network_evaluation_budget() -> None:
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    document["shared_sampling"]["strong_form_interior_points"] = 1023

    with patch.object(Path, "read_text", return_value=json.dumps(document)):
        with pytest.raises(VerticalSliceContractError, match="equal network point evaluations"):
            load_fixed_vertical_slice("changed.json")
