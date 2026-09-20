from __future__ import annotations

import json
from pathlib import Path

import pytest

from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    SourceAdapterContractError,
    load_source_adapter_contract,
    require_upstream_checkout_head,
    stage_a_budget,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs" / "physics" / "pinn_lwr_wepinn_source_adapter_v0.1.json"


def _document() -> dict[str, object]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _write(tmp_path: Path, document: dict[str, object]) -> Path:
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_fixed_contract_loads_and_has_nonoverlapping_balanced_cohort() -> None:
    contract = load_source_adapter_contract(CONFIG)
    assert [row.family for row in contract.scenarios].count("MOVING_SHOCK") == 2
    assert [row.family for row in contract.scenarios].count("STATIONARY_SHOCK") == 2
    assert [row.family for row in contract.scenarios].count("RAREFACTION") == 2
    assert not ({row.scenario_id for row in contract.scenarios} & {f"MS{i:02d}" for i in range(1, 17)})


def test_budget_is_explicit_and_does_not_count_fv_as_optimizer_work() -> None:
    budget = stage_a_budget(load_source_adapter_contract(CONFIG))
    assert budget == {
        "scenario_count": 6,
        "neural_method_count": 2,
        "optimizer_steps_per_method_scenario": 2000,
        "development_optimizer_steps": 24000,
        "preflight_optimizer_steps": 2,
        "maximum_optimizer_steps": 24002,
        "fv_space_cells": 800,
        "maximum_fv_time_steps_per_scenario": 214,
        "maximum_fv_time_steps": 1284,
        "maximum_fv_cell_updates": 1027200,
        "validation_calls_per_method_scenario": 11,
        "weak_face_points_per_step": 120000,
        "boundary_points_per_step": 1920,
        "weak_total_points_per_step": 121920,
        "strong_interior_points_per_step": 2500,
        "strong_total_points_per_step": 4520,
        "weak_training_network_point_evaluations": 1463040000,
        "weak_validation_network_point_evaluations": 8046720,
        "weak_preflight_network_point_evaluations": 121920,
        "maximum_weak_network_point_evaluations": 1471208640,
        "strong_training_network_point_evaluations": 54240000,
        "strong_validation_network_point_evaluations": 298320,
        "strong_preflight_network_point_evaluations": 4520,
        "maximum_strong_network_point_evaluations": 54542840,
        "maximum_all_neural_network_point_evaluations": 1525751480,
    }


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("upstream", "commit"), "0" * 40),
        (("problem", "boundary_condition"), "PERIODIC"),
        (("preserved_upstream_profile", "network", "hidden_width"), 64),
        (("preserved_upstream_profile", "control_volumes", "gauss_legendre_face_order"), 4),
        (("preserved_upstream_profile", "finite_volume_reference", "space_cells"), 400),
        (("preserved_upstream_profile", "finite_volume_reference", "cfl"), 0.8),
        (("preserved_upstream_profile", "optimization", "adam_steps"), 1999),
        (("preserved_upstream_profile", "optimization", "early_stopping"), False),
        (("preserved_upstream_profile", "optimization", "tensor_dtype"), "FLOAT64"),
        (("traffic_specific_adaptations", "density_output"), "IDENTITY"),
        (("traffic_specific_adaptations", "entropy_flux"), "not-the-Kruzkov-flux"),
        (("cohort_policy", "development_results_cannot_populate_future_gp1_confirmation"), False),
        (("next_stage_blockers", "incident_interface_requires_entropy_germ_contract"), False),
        (("claim_boundary", "highest_permitted_result_status"), "PUBLICATION_PERFORMANCE_CONFIRMED"),
        (("claim_boundary", "gp1_decision_authorized"), True),
    ],
)
def test_source_or_claim_changes_fail_closed(tmp_path: Path, path: tuple[str, ...], value: object) -> None:
    document = _document()
    cursor: dict[str, object] = document
    for key in path[:-1]:
        cursor = cursor[key]  # type: ignore[assignment]
    cursor[path[-1]] = value
    with pytest.raises(SourceAdapterContractError):
        load_source_adapter_contract(_write(tmp_path, document))


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("problem", "equation"), "rho_t - f(rho)_x = 0"),
        (("problem", "domain", "x_min"), -1.0),
        (("problem", "domain", "x_max"), 2.0),
        (("problem", "domain", "t_min"), 0.01),
        (("problem", "domain", "t_max"), 0.25),
        (("problem", "fundamental_diagram", "free_flow_speed"), 1.1),
        (("problem", "fundamental_diagram", "congestion_wave_speed"), 0.6),
        (("problem", "fundamental_diagram", "jam_density"), 1.1),
        (("preserved_upstream_profile", "entropy", "aggregation"), "MAX_POSITIVE_DEFECT"),
        (("traffic_specific_adaptations", "replace_scalar_flux_only"), False),
        (("traffic_specific_adaptations", "reference_solution"), "GODUNOV_FV_ONLY"),
        (("cohort_policy", "scenarios_per_family"), 3),
        (("execution", "paired_candidate_and_comparator_same_device"), False),
        (
            ("execution", "run_order"),
            [
                "SOURCE_PARITY_PREFLIGHT",
                "LWR-SF-A02",
                "LWR-SF-A01",
                "LWR-SF-A03",
                "LWR-SF-A04",
                "LWR-SF-A05",
                "LWR-SF-A06",
            ],
        ),
        (("execution", "allowed_output_files"), ["run-summary.json", "run.log", "model.pt"]),
        (("execution", "save_checkpoints"), True),
        (("execution", "save_field_trajectories"), True),
    ],
)
def test_remaining_execution_affecting_fields_fail_closed(
    tmp_path: Path, path: tuple[str, ...], value: object
) -> None:
    document = _document()
    cursor: dict[str, object] = document
    for key in path[:-1]:
        cursor = cursor[key]  # type: ignore[assignment]
    cursor[path[-1]] = value
    with pytest.raises(SourceAdapterContractError):
        load_source_adapter_contract(_write(tmp_path, document))


def test_server_checkout_head_must_match_fixed_upstream_source() -> None:
    contract = load_source_adapter_contract(CONFIG)
    require_upstream_checkout_head(contract, "f68c6f3a13465cd29e0b045e61e178e01ae62ec8\n")
    with pytest.raises(SourceAdapterContractError, match="upstream.checkout_head"):
        require_upstream_checkout_head(contract, "0" * 40)


def test_relabelled_ms01_physics_is_not_a_new_scenario(tmp_path: Path) -> None:
    document = _document()
    scenarios = document["development_scenarios"]
    assert isinstance(scenarios, list)
    scenarios[0].update(
        left_density=0.20,
        right_density=0.80,
        discontinuity=0.60,
    )
    with pytest.raises(SourceAdapterContractError, match="fixed six-record"):
        load_source_adapter_contract(_write(tmp_path, document))


@pytest.mark.parametrize(
    ("left_density", "right_density", "discontinuity"),
    [
        (0.08, 0.20, 0.35),
        (0.60, 0.70, 0.50),
    ],
)
def test_same_branch_contact_is_not_a_moving_shock(
    tmp_path: Path,
    left_density: float,
    right_density: float,
    discontinuity: float,
) -> None:
    document = _document()
    scenarios = document["development_scenarios"]
    assert isinstance(scenarios, list)
    scenarios[0].update(
        left_density=left_density,
        right_density=right_density,
        discontinuity=discontinuity,
    )
    with pytest.raises(SourceAdapterContractError, match="not a cross-critical"):
        load_source_adapter_contract(_write(tmp_path, document))


def test_misclassified_stationary_shock_is_rejected(tmp_path: Path) -> None:
    document = _document()
    scenarios = document["development_scenarios"]
    assert isinstance(scenarios, list)
    scenarios[2]["right_density"] = 0.79
    with pytest.raises(SourceAdapterContractError, match="not stationary"):
        load_source_adapter_contract(_write(tmp_path, document))


def test_rarefaction_that_reaches_boundary_is_rejected(tmp_path: Path) -> None:
    document = _document()
    scenarios = document["development_scenarios"]
    assert isinstance(scenarios, list)
    scenarios[4]["discontinuity"] = 0.10
    with pytest.raises(SourceAdapterContractError, match="reaches a boundary"):
        load_source_adapter_contract(_write(tmp_path, document))
