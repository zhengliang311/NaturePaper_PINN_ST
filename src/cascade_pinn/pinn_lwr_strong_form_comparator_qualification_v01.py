"""Prospective project-native strong-form LWR comparator qualification.

The module owns the fixed A01--A06 training/evaluation contract.  It deliberately
does not execute on import; the thin server runner performs the platform and
dependency checks before importing this file.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import time
from typing import Any, Callable

import numpy as np

from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    AdapterScenario,
    SourceAdapterContract,
    load_source_adapter_contract,
)
from cascade_pinn.pinn_lwr_wepinn_stage_a_development_v01 import (
    exact_domain_mass,
    exact_riemann_cell_averages,
)
from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    gauss_legendre_unit,
    shock_position_from_cell_averages,
)


INVISCID_METHOD = "PROJECT_NATIVE_SIGMOID_INVISCID"
GLOBAL_AV_METHOD = "PROJECT_NATIVE_SIGMOID_LEARNABLE_GLOBAL_AV"
METHOD_ORDER = (INVISCID_METHOD, GLOBAL_AV_METHOD)
SEED_OFFSETS = (0, 10_000, 20_000, 30_000)
SCENARIO_IDS = tuple(f"LWR-SF-A0{index}" for index in range(1, 7))
SHOCK_SCENARIO_IDS = SCENARIO_IDS[:4]
RAREFACTION_SCENARIO_IDS = SCENARIO_IDS[4:]
SCHEMA_VERSION = "PINN-LWR-STRONG-FORM-COMPARATOR-QUALIFICATION-v0.1"
RUNNER_REVISION = "PINN-LWR-STRONG-FORM-COMPARATOR-QUALIFICATION-RUNNER-v0.1"
SUCCESS_STATUS = "PROJECT_NATIVE_STRONG_FORM_COMPARATOR_QUALIFIED"
NEGATIVE_STATUS = "QUALIFICATION_NEGATIVE_NO_ELIGIBLE_COMPARATOR"
REVISION_PATTERN = re.compile(r"[0-9a-f]{40}")


class StrongComparatorQualificationError(RuntimeError):
    """Raised when the frozen qualification contract or execution is invalid."""


@dataclass(frozen=True)
class StrongComparatorQualification:
    document: dict[str, Any]
    source_contract: SourceAdapterContract
    project_native_profile: dict[str, Any]

    @property
    def scenarios(self) -> tuple[AdapterScenario, ...]:
        return self.source_contract.scenarios

    @property
    def snapshot_times(self) -> tuple[float, ...]:
        return tuple(float(value) for value in self.document["evaluation"]["snapshot_times"])

    def seeds(self, scenario: AdapterScenario) -> tuple[int, ...]:
        return tuple(scenario.seed + offset for offset in SEED_OFFSETS)


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise StrongComparatorQualificationError(f"{key} must be an object")
    return value


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise StrongComparatorQualificationError(f"{name} must equal {expected!r}")


def _positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise StrongComparatorQualificationError(f"{name} must be a positive integer")
    return value


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StrongComparatorQualificationError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0.0):
        suffix = " and positive" if positive else ""
        raise StrongComparatorQualificationError(f"{name} must be finite{suffix}")
    return result


def require_project_revision(value: object) -> str:
    if not isinstance(value, str) or REVISION_PATTERN.fullmatch(value) is None:
        raise StrongComparatorQualificationError(
            "project_revision must be exactly 40 lowercase hexadecimal characters"
        )
    return value


def _load_json(path: str | Path) -> dict[str, Any]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise StrongComparatorQualificationError(f"{path} must contain a JSON object")
    return document


def expected_budget(document: dict[str, Any], contract: SourceAdapterContract) -> dict[str, int]:
    """Derive the complete planned budget from the fixed design dimensions."""

    training = _mapping(document, "shared_training")
    validation = _mapping(document, "validation")
    evaluation = _mapping(document, "evaluation")
    finite_volume = _mapping(document, "finite_volume_reference")
    scenario_count = len(contract.scenarios)
    method_count = len(METHOD_ORDER)
    seed_count = len(SEED_OFFSETS)
    run_count = scenario_count * method_count * seed_count
    optimizer_steps_per_run = int(training["optimizer_steps"])
    initial_points = int(training["initial_condition_cells"]) * int(
        training["initial_condition_quadrature_order"]
    )
    boundary_points = 2 * int(training["boundary_time_points_per_side"])
    interior_points = int(training["interior_points"])
    points_per_loss = initial_points + boundary_points + interior_points
    validation_interval = int(validation["validation_every_steps"])
    validation_calls_per_run = 1 + optimizer_steps_per_run // validation_interval
    state_count = 2 * run_count
    state_points = (
        len(evaluation["snapshot_times"])
        * int(evaluation["spatial_cells"])
        * int(evaluation["cell_average_quadrature_order"])
    )
    fv_cells = int(finite_volume["space_cells"])
    dx = 1.0 / fv_cells
    cfl = float(finite_volume["cfl"])
    positive_times = [float(value) for value in evaluation["snapshot_times"] if value > 0.0]
    steps_per_scenario = sum(
        math.ceil(
            time_value
            * max(contract.free_flow_speed, contract.congestion_wave_speed)
            / (cfl * dx)
            - 1e-12
        )
        for time_value in positive_times
    )
    optimizer_steps = run_count * optimizer_steps_per_run
    training_points = optimizer_steps * points_per_loss
    validation_calls = run_count * validation_calls_per_run
    validation_points = validation_calls * points_per_loss
    metric_points = state_count * state_points
    fv_steps = scenario_count * steps_per_scenario
    return {
        "scenario_count": scenario_count,
        "method_count": method_count,
        "algorithmic_seeds_per_scenario": seed_count,
        "training_run_count": run_count,
        "optimizer_steps": optimizer_steps,
        "backward_passes": optimizer_steps,
        "training_network_point_evaluations": training_points,
        "validation_calls": validation_calls,
        "validation_network_point_evaluations": validation_points,
        "state_evaluation_count": state_count,
        "state_metric_network_point_evaluations": metric_points,
        "all_neural_network_point_evaluations": (
            training_points + validation_points + metric_points
        ),
        "finite_volume_solver_calls": scenario_count * len(positive_times),
        "finite_volume_time_step_ceiling": fv_steps,
        "finite_volume_cell_update_ceiling": fv_steps * fv_cells,
        "lbfgs_steps": 0,
    }


def load_strong_comparator_qualification(
    config_path: str | Path,
    source_contract_path: str | Path,
    project_native_profile_path: str | Path,
) -> StrongComparatorQualification:
    document = _load_json(config_path)
    source_contract = load_source_adapter_contract(source_contract_path)
    profile = _load_json(project_native_profile_path)

    for key, expected in {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": SCHEMA_VERSION,
        "status": "PROSPECTIVE_NOT_EXECUTED",
        "scope": "CONSUMED_A01_A06_PROJECT_NATIVE_STRONG_FORM_COMPARATOR_QUALIFICATION_ONLY",
        "runner_revision": RUNNER_REVISION,
        "source_adapter_schema": "PINN-LWR-WEPINN-SOURCE-ADAPTER-v0.1",
    }.items():
        _exact(document.get(key), expected, name=key)

    profile_source = _mapping(document, "project_native_profile_source")
    _exact(
        profile_source.get("path"),
        "configs/physics/pinn_moving_shock_vertical_slice_v0.2.json",
        name="project_native_profile_source.path",
    )
    for key, expected in {
        "schema_version": "PINN-MOVING-SHOCK-VERTICAL-SLICE-v0.1",
        "experiment_id": "PINN-MOVING-SHOCK-COVERAGE-REVISION-v0.2",
    }.items():
        _exact(profile_source.get(key), expected, name=f"project_native_profile_source.{key}")
        _exact(profile.get(key), expected, name=f"project_native_profile.{key}")

    cohort = _mapping(document, "cohort")
    _exact(cohort.get("scenario_ids"), list(SCENARIO_IDS), name="cohort.scenario_ids")
    _exact(
        tuple(row.scenario_id for row in source_contract.scenarios),
        SCENARIO_IDS,
        name="source_adapter.scenario_ids",
    )
    _exact(cohort.get("already_consumed_development_scenarios"), True, name="cohort.consumed")
    _exact(cohort.get("future_confirmation_eligible"), False, name="cohort.confirmation")
    _exact(cohort.get("algorithmic_seed_offsets"), list(SEED_OFFSETS), name="cohort.seed_offsets")
    _exact(
        cohort.get("seeds_are_algorithmic_stability_not_scientific_replicates"),
        True,
        name="cohort.seed_interpretation",
    )
    _exact(document.get("method_order"), list(METHOD_ORDER), name="method_order")

    shared_model = _mapping(document, "shared_model")
    expected_model = {
        "input_coordinates": ["x", "t"],
        "coordinate_normalization": "AFFINE_TO_MINUS_ONE_PLUS_ONE",
        "hidden_layers": 4,
        "hidden_width": 64,
        "activation": "TANH",
        "output_transform": "JAM_DENSITY_TIMES_SIGMOID",
        "initialization": "XAVIER_UNIFORM_ZERO_BIAS",
        "dtype": "FLOAT64",
    }
    for key, expected in expected_model.items():
        _exact(shared_model.get(key), expected, name=f"shared_model.{key}")
    for key in ("hidden_layers", "hidden_width"):
        _exact(
            shared_model[key],
            profile["shared_model"][key],
            name=f"profile parity shared_model.{key}",
        )
    for key in ("activation", "output_transform", "initialization"):
        _exact(
            shared_model[key],
            profile["shared_model"][key],
            name=f"profile parity shared_model.{key}",
        )

    training = _mapping(document, "shared_training")
    expected_training = {
        "optimizer": "ADAM",
        "learning_rate": 0.001,
        "optimizer_steps": 4096,
        "early_stopping": False,
        "initial_condition_cells": 128,
        "initial_condition_quadrature_order": 4,
        "boundary_time_points_per_side": 128,
        "interior_points": 4096,
        "fixed_training_points_for_all_steps": True,
        "reset_same_seed_before_each_method": True,
        "strong_residual_normalization": (
            "RHO_J_OVER_FINAL_TIME_PLUS_CAPACITY_OVER_ROAD_LENGTH"
        ),
    }
    for key, expected in expected_training.items():
        _exact(training.get(key), expected, name=f"shared_training.{key}")
    profile_sampling = profile["shared_sampling"]
    profile_optimization = profile["shared_optimization"]
    for key, profile_key in {
        "learning_rate": "learning_rate",
        "optimizer_steps": "optimizer_steps",
        "early_stopping": "early_stopping",
    }.items():
        _exact(training[key], profile_optimization[profile_key], name=f"profile parity {key}")
    for key, profile_key in {
        "initial_condition_cells": "initial_condition_cells",
        "initial_condition_quadrature_order": "initial_condition_quadrature_order",
        "boundary_time_points_per_side": "boundary_time_points_per_side",
        "interior_points": "strong_form_interior_points",
    }.items():
        _exact(training[key], profile_sampling[profile_key], name=f"profile parity {key}")
    _exact(
        training.get("loss_weights"),
        {"initial_condition": 10.0, "boundary_trace": 10.0, "physics": 1.0},
        name="shared_training.loss_weights",
    )
    for key in ("initial_condition", "boundary_trace", "physics"):
        _exact(
            training["loss_weights"][key],
            profile["loss_weights"][key],
            name=f"profile parity loss_weights.{key}",
        )

    validation = _mapping(document, "validation")
    for key, expected in {
        "fixed_independent_points": True,
        "validation_every_steps": 256,
        "include_step_zero": True,
        "include_terminal_step": True,
        "initial_condition_cells": 128,
        "initial_condition_quadrature_order": 4,
        "initial_cell_partition": "INDEPENDENT_JITTERED_STRATIFIED_PARTITION",
        "boundary_time_points_per_side": 128,
        "boundary_times": "INDEPENDENT_FIXED_UNIFORM_RANDOM",
        "interior_points": 4096,
        "best_state_tie_rule": "FIRST_STRICT_MINIMUM",
        "terminal_evaluation_before_best_state_restore": True,
        "best_state_restore_includes_exact_model_and_global_viscosity_state": True,
    }.items():
        _exact(validation.get(key), expected, name=f"validation.{key}")

    methods = _mapping(document, "methods")
    _exact(set(methods), set(METHOD_ORDER), name="methods")
    _exact(
        methods[INVISCID_METHOD],
        {"residual": "rho_t + d_x f(rho)", "artificial_viscosity": False},
        name=INVISCID_METHOD,
    )
    _exact(
        methods[GLOBAL_AV_METHOD],
        {
            "residual": "rho_t + d_x f(rho) - nu*rho_xx",
            "nu_parameterization": "softplus(eta)",
            "initial_nu": 0.0025,
            "viscosity_penalty": "nu^2",
            "viscosity_penalty_weight": 1.0,
            "localized_viscosity": False,
        },
        name=GLOBAL_AV_METHOD,
    )
    basis = _mapping(document, "theoretical_method_basis")
    _exact(basis.get("url"), "https://arxiv.org/abs/2203.08802", name="basis.url")
    _exact(
        basis.get("used_component"),
        "LEARNABLE_GLOBAL_ARTIFICIAL_VISCOSITY_MOTIVATION",
        name="basis.used_component",
    )
    _exact(basis.get("reproduction_claimed"), False, name="basis.reproduction_claimed")
    _exact(basis.get("localized_viscosity_implemented"), False, name="basis.localized")

    evaluation = _mapping(document, "evaluation")
    for key, expected in {
        "state_order": ["TERMINAL_OPTIMIZER_STATE", "BEST_VALIDATION_STATE"],
        "snapshot_times": [0.0, 0.12, 0.24],
        "positive_time_error_is_primary": True,
        "t0_error_reported_separately": True,
        "spatial_cells": 400,
        "cell_average_quadrature_order": 4,
        "relative_error_denominator_floor": 1e-14,
        "shock_minimum_resolved_jump_fraction": 0.5,
        "shock_non_detection_rule": (
            "NULL_POSITION_NULL_ERROR_AND_DETECTION_FALSE_WITHOUT_IMPUTATION"
        ),
        "zero_field_collapse_definition": (
            "ANY_SNAPSHOT_MAXIMUM_DENSITY_LE_1E-7"
        ),
        "density_domain_tolerance": 1e-12,
    }.items():
        _exact(evaluation.get(key), expected, name=f"evaluation.{key}")

    finite_volume = _mapping(document, "finite_volume_reference")
    for key, expected in {
        "method": "PROJECT_NATIVE_GODUNOV_CTM",
        "space_cells": 800,
        "cfl": 0.9,
        "maximum_relative_l1_error": 0.015,
        "run_policy": "ONE_FRESH_RUN_PER_POSITIVE_TIME_AND_SCENARIO",
    }.items():
        _exact(finite_volume.get(key), expected, name=f"finite_volume_reference.{key}")

    qualification = _mapping(document, "qualification")
    for key, expected in {
        "all_training_runs_must_be_technical": True,
        "all_evaluated_states_must_have_no_nonfinite_values": True,
        "all_evaluated_states_must_remain_in_density_domain": True,
        "all_evaluated_states_must_not_be_zero_fields": True,
        "shock_scenario_ids": list(SHOCK_SCENARIO_IDS),
        "rarefaction_scenario_ids": list(RAREFACTION_SCENARIO_IDS),
        "minimum_full_two_time_shock_detection_seeds_per_method_scenario": 3,
        "maximum_median_detected_shock_localization_error": 0.02,
        "maximum_four_seed_median_best_positive_time_relative_l1_shock": 0.15,
        "maximum_four_seed_median_best_positive_time_relative_l1_rarefaction": 0.10,
        "maximum_four_seed_median_best_positive_time_relative_mass_error": 0.02,
        "minimum_individual_threshold_passing_seeds_per_method_scenario": 3,
    }.items():
        _exact(qualification.get(key), expected, name=f"qualification.{key}")
    global_av = _mapping(qualification, "global_av_selection")
    for key, expected in {
        "must_be_eligible": True,
        "must_have_strictly_lower_equal_scenario_aggregate_median_error_than_inviscid": True,
        "minimum_absolute_equal_scenario_aggregate_median_improvement": 0.005,
        "shock_seed_pair_win_definition": (
            "GLOBAL_AV_BEST_POSITIVE_TIME_RELATIVE_L1_STRICTLY_LOWER_THAN_INVISCID"
        ),
        "minimum_shock_seed_pair_wins": 12,
        "shock_seed_pair_count": 16,
        "maximum_each_rarefaction_scenario_median_degradation_fraction": 0.05,
    }.items():
        _exact(global_av.get(key), expected, name=f"global_av_selection.{key}")

    runtime = _mapping(document, "runtime")
    for key, expected in {
        "server_only": True,
        "platform": "Linux",
        "python": ">=3.11,<3.14",
        "numpy": ">=2,<3",
        "torch": ">=2.6,<3",
        "cuda_required": True,
        "required_prelaunch_environment": {"CUBLAS_WORKSPACE_CONFIG": ":4096:8"},
    }.items():
        _exact(runtime.get(key), expected, name=f"runtime.{key}")
    outputs = _mapping(document, "outputs")
    _exact(outputs.get("allowed_files"), ["run.log", "run-summary.json"], name="outputs")
    for key in ("save_checkpoints", "save_field_trajectories", "save_training_history"):
        _exact(outputs.get(key), False, name=f"outputs.{key}")
    claims = _mapping(document, "claim_boundary")
    _exact(
        claims.get("highest_permitted_positive_status"),
        SUCCESS_STATUS,
        name="claim_boundary.highest_permitted_positive_status",
    )
    for key in (
        "gp1_decision_authorized",
        "holdout_claim_authorized",
        "we_pinn_claim_authorized",
        "discontinuous_flux_claim_authorized",
        "city_scale_claim_authorized",
        "publication_claim_authorized",
    ):
        _exact(claims.get(key), False, name=f"claim_boundary.{key}")

    _exact(document.get("budget"), expected_budget(document, source_contract), name="budget")
    return StrongComparatorQualification(document, source_contract, profile)


def inverse_softplus(value: float) -> float:
    positive = _finite(value, name="softplus target", positive=True)
    return positive + math.log(-math.expm1(-positive))


def capture_complete_state(model: Any, eta: Any | None) -> dict[str, Any]:
    return {
        "model_state_dict": copy.deepcopy(model.state_dict()),
        "eta": None if eta is None else eta.detach().clone(),
    }


def restore_complete_state(model: Any, eta: Any | None, state: dict[str, Any]) -> None:
    model.load_state_dict(state["model_state_dict"])
    saved_eta = state["eta"]
    if (eta is None) != (saved_eta is None):
        raise StrongComparatorQualificationError("best-state viscosity membership changed")
    if eta is not None:
        eta.data.copy_(saved_eta)
    observed = model.state_dict()
    for key, expected in state["model_state_dict"].items():
        if key not in observed or not bool(observed[key].detach().equal(expected)):
            raise StrongComparatorQualificationError(
                f"best model state did not restore exactly: {key}"
            )
    if eta is not None and not bool(eta.detach().equal(saved_eta)):
        raise StrongComparatorQualificationError(
            "best global-viscosity state did not restore exactly"
        )


def _map_nodes(nodes: np.ndarray, low: Any, high: Any) -> np.ndarray:
    low_array = np.asarray(low, dtype=np.float64)
    high_array = np.asarray(high, dtype=np.float64)
    return 0.5 * (low_array[..., None] + high_array[..., None]) + 0.5 * (
        high_array[..., None] - low_array[..., None]
    ) * nodes


def _coordinates(x: Any, t: Any) -> np.ndarray:
    x_array, t_array = np.broadcast_arrays(
        np.asarray(x, dtype=np.float64), np.asarray(t, dtype=np.float64)
    )
    return np.column_stack((x_array.reshape(-1), t_array.reshape(-1)))


def _sample_arrays(
    experiment: StrongComparatorQualification,
    scenario: AdapterScenario,
    seed: int,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    training = experiment.document["shared_training"]
    validation = experiment.document["validation"]
    final_time = experiment.source_contract.final_time
    cell_count = int(training["initial_condition_cells"])
    q = int(training["initial_condition_quadrature_order"])
    nodes, weights = gauss_legendre_unit(q)
    train_edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    train_x = _map_nodes(nodes, train_edges[:-1], train_edges[1:])
    train_boundary_count = int(training["boundary_time_points_per_side"])
    train_boundary_times = np.linspace(
        0.0, final_time, train_boundary_count + 2, dtype=np.float64
    )[1:-1]
    train_rng = np.random.default_rng(seed)
    train = {
        "initial_coordinates": _coordinates(train_x, np.zeros_like(train_x)),
        "initial_targets": exact_riemann_cell_averages(
            experiment.source_contract, scenario, train_edges, 0.0
        ),
        "initial_weights": weights,
        "boundary_left": _coordinates(np.zeros(train_boundary_count), train_boundary_times),
        "boundary_right": _coordinates(np.ones(train_boundary_count), train_boundary_times),
        "interior": _coordinates(
            train_rng.uniform(0.0, 1.0, int(training["interior_points"])),
            train_rng.uniform(0.0, final_time, int(training["interior_points"])),
        ),
    }

    validation_rng = np.random.default_rng(seed + 1_000_000_007)
    dx = 1.0 / cell_count
    validation_edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    validation_edges[1:-1] += validation_rng.uniform(
        -0.25 * dx, 0.25 * dx, cell_count - 1
    )
    if not bool(np.all(np.diff(validation_edges) > 0.0)):
        raise StrongComparatorQualificationError("validation cell partition is not increasing")
    validation_x = _map_nodes(nodes, validation_edges[:-1], validation_edges[1:])
    validation_boundary_count = int(validation["boundary_time_points_per_side"])
    validation_boundary_times = np.sort(
        validation_rng.uniform(0.0, final_time, validation_boundary_count)
    )
    valid = {
        "initial_coordinates": _coordinates(validation_x, np.zeros_like(validation_x)),
        "initial_targets": exact_riemann_cell_averages(
            experiment.source_contract, scenario, validation_edges, 0.0
        ),
        "initial_weights": weights,
        "boundary_left": _coordinates(
            np.zeros(validation_boundary_count), validation_boundary_times
        ),
        "boundary_right": _coordinates(
            np.ones(validation_boundary_count), validation_boundary_times
        ),
        "interior": _coordinates(
            validation_rng.uniform(0.0, 1.0, int(validation["interior_points"])),
            validation_rng.uniform(
                0.0, final_time, int(validation["interior_points"])
            ),
        ),
    }
    return train, valid


def _tensor_bundle(torch_module: Any, arrays: dict[str, np.ndarray], device: Any) -> dict[str, Any]:
    return {
        key: torch_module.as_tensor(value, dtype=torch_module.float64, device=device)
        for key, value in arrays.items()
    }


def _reset_torch_seed(torch_module: Any, seed: int) -> None:
    torch_module.manual_seed(seed)
    torch_module.cuda.manual_seed_all(seed)


def _build_model(
    torch_module: Any,
    experiment: StrongComparatorQualification,
    device: Any,
) -> Any:
    width = int(experiment.document["shared_model"]["hidden_width"])
    layer_count = int(experiment.document["shared_model"]["hidden_layers"])
    final_time = experiment.source_contract.final_time
    jam_density = experiment.source_contract.jam_density

    class DensityMLP(torch_module.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            dimensions = [2, *([width] * layer_count), 1]
            modules: list[Any] = []
            for index in range(len(dimensions) - 1):
                linear = torch_module.nn.Linear(dimensions[index], dimensions[index + 1])
                torch_module.nn.init.xavier_uniform_(linear.weight)
                torch_module.nn.init.zeros_(linear.bias)
                modules.append(linear)
                if index < len(dimensions) - 2:
                    modules.append(torch_module.nn.Tanh())
            self.network = torch_module.nn.Sequential(*modules)

        def forward(self, coordinates: Any) -> Any:
            x = 2.0 * coordinates[:, 0:1] - 1.0
            t = 2.0 * coordinates[:, 1:2] / final_time - 1.0
            raw = self.network(torch_module.cat((x, t), dim=1))
            return jam_density * torch_module.sigmoid(raw)

    return DensityMLP().to(device=device, dtype=torch_module.float64)


def _global_nu(torch_module: Any, eta: Any | None) -> Any | None:
    return None if eta is None else torch_module.nn.functional.softplus(eta)


def _loss_components(
    *,
    torch_module: Any,
    model: Any,
    eta: Any | None,
    tensors: dict[str, Any],
    experiment: StrongComparatorQualification,
    scenario: AdapterScenario,
    method_id: str,
) -> dict[str, Any]:
    training = experiment.document["shared_training"]
    q = int(training["initial_condition_quadrature_order"])
    predictions = model(tensors["initial_coordinates"]).reshape(-1, q)
    initial_average = 0.5 * torch_module.sum(
        tensors["initial_weights"][None, :] * predictions, dim=1
    )
    initial_loss = torch_module.mean(
        (initial_average - tensors["initial_targets"]) ** 2
    )
    left = model(tensors["boundary_left"])
    right = model(tensors["boundary_right"])
    boundary_loss = 0.5 * (
        torch_module.mean((left - scenario.left_density) ** 2)
        + torch_module.mean((right - scenario.right_density) ** 2)
    )

    coordinates = tensors["interior"].detach().clone().requires_grad_(True)
    density = model(coordinates)
    density_gradient = torch_module.autograd.grad(
        density,
        coordinates,
        grad_outputs=torch_module.ones_like(density),
        create_graph=True,
    )[0]
    flux = torch_module.minimum(
        experiment.source_contract.free_flow_speed * density,
        experiment.source_contract.congestion_wave_speed
        * (experiment.source_contract.jam_density - density),
    )
    flux_x = torch_module.autograd.grad(
        flux,
        coordinates,
        grad_outputs=torch_module.ones_like(flux),
        create_graph=True,
    )[0][:, 0:1]
    residual = density_gradient[:, 1:2] + flux_x
    nu = _global_nu(torch_module, eta)
    if method_id == GLOBAL_AV_METHOD:
        if nu is None:
            raise StrongComparatorQualificationError("global-AV method has no viscosity state")
        density_xx = torch_module.autograd.grad(
            density_gradient[:, 0:1],
            coordinates,
            grad_outputs=torch_module.ones_like(density_gradient[:, 0:1]),
            create_graph=True,
        )[0][:, 0:1]
        residual = residual - nu * density_xx
        viscosity_penalty = nu**2
    elif method_id == INVISCID_METHOD:
        if nu is not None:
            raise StrongComparatorQualificationError("inviscid method acquired viscosity state")
        viscosity_penalty = torch_module.zeros(
            (), dtype=torch_module.float64, device=density.device
        )
    else:
        raise StrongComparatorQualificationError(f"unsupported method {method_id!r}")
    capacity = (
        experiment.source_contract.free_flow_speed
        * experiment.source_contract.congestion_wave_speed
        * experiment.source_contract.jam_density
        / (
            experiment.source_contract.free_flow_speed
            + experiment.source_contract.congestion_wave_speed
        )
    )
    residual_scale = (
        experiment.source_contract.jam_density / experiment.source_contract.final_time
        + capacity
    )
    physics_loss = torch_module.mean((residual / residual_scale) ** 2)
    weights = training["loss_weights"]
    total = (
        float(weights["initial_condition"]) * initial_loss
        + float(weights["boundary_trace"]) * boundary_loss
        + float(weights["physics"]) * physics_loss
        + float(
            experiment.document["methods"][GLOBAL_AV_METHOD]["viscosity_penalty_weight"]
            if method_id == GLOBAL_AV_METHOD
            else 0.0
        )
        * viscosity_penalty
    )
    return {
        "total": total,
        "initial_condition": initial_loss,
        "boundary_trace": boundary_loss,
        "physics": physics_loss,
        "viscosity_penalty": viscosity_penalty,
        "nu": nu,
    }


def _finite_scalar(torch_module: Any, value: Any, *, name: str) -> float:
    if not torch_module.is_tensor(value) or value.numel() != 1:
        raise StrongComparatorQualificationError(f"{name} is not a scalar tensor")
    number = float(value.detach().cpu().item())
    if not math.isfinite(number):
        raise StrongComparatorQualificationError(f"{name} is non-finite")
    return number


def _component_record(torch_module: Any, components: dict[str, Any]) -> dict[str, float | None]:
    return {
        key: (None if value is None else _finite_scalar(torch_module, value, name=key))
        for key, value in components.items()
        if key != "total"
    } | {"total": _finite_scalar(torch_module, components["total"], name="total")}


def _predict_numpy(
    torch_module: Any,
    model: Any,
    coordinates: np.ndarray,
    device: Any,
) -> np.ndarray:
    model.eval()
    pieces: list[np.ndarray] = []
    with torch_module.no_grad():
        for start in range(0, coordinates.shape[0], 65_536):
            batch = torch_module.as_tensor(
                coordinates[start : start + 65_536],
                dtype=torch_module.float64,
                device=device,
            )
            pieces.append(model(batch).detach().cpu().numpy().reshape(-1))
    return np.concatenate(pieces).astype(np.float64, copy=False)


def _zero_field_summary(per_snapshot: list[dict[str, Any]]) -> dict[str, bool]:
    positive = [row for row in per_snapshot if float(row["time"]) > 0.0]
    return {
        "any_snapshot": any(bool(row["zero_field_collapse"]) for row in per_snapshot),
        "any_positive_time": any(
            bool(row["zero_field_collapse"]) for row in positive
        ),
    }


def _evaluate_state(
    *,
    torch_module: Any,
    model: Any,
    eta: Any | None,
    experiment: StrongComparatorQualification,
    scenario: AdapterScenario,
    device: Any,
    state_name: str,
    execution: dict[str, int],
) -> dict[str, Any]:
    evaluation = experiment.document["evaluation"]
    cell_count = int(evaluation["spatial_cells"])
    q = int(evaluation["cell_average_quadrature_order"])
    nodes, weights = gauss_legendre_unit(q)
    edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    x = _map_nodes(nodes, edges[:-1], edges[1:])
    dx = 1.0 / cell_count
    floor = float(evaluation["relative_error_denominator_floor"])
    point_values: list[np.ndarray] = []
    per_snapshot: list[dict[str, Any]] = []
    for time_value in experiment.snapshot_times:
        coordinates = _coordinates(x, np.full_like(x, time_value))
        points = _predict_numpy(torch_module, model, coordinates, device).reshape(cell_count, q)
        averages = 0.5 * np.sum(weights[None, :] * points, axis=1)
        truth = exact_riemann_cell_averages(
            experiment.source_contract, scenario, edges, time_value
        )
        absolute_l1 = float(dx * np.sum(np.abs(averages - truth)))
        denominator = float(dx * np.sum(np.abs(truth)))
        predicted_mass = float(dx * np.sum(averages))
        truth_mass = exact_domain_mass(experiment.source_contract, scenario, time_value)
        relative_mass_error = abs(predicted_mass - truth_mass) / max(abs(truth_mass), floor)
        exact_shock_position: float | None = None
        observed_shock_position: float | None = None
        localization_error: float | None = None
        shock_detected = False
        if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}:
            exact_shock_position = (
                scenario.discontinuity
                + experiment.source_contract.shock_speed(scenario) * time_value
            )
            observed_shock_position = shock_position_from_cell_averages(
                averages,
                edges,
                left_density=scenario.left_density,
                right_density=scenario.right_density,
                minimum_resolved_jump_fraction=float(
                    evaluation["shock_minimum_resolved_jump_fraction"]
                ),
            )
            shock_detected = observed_shock_position is not None
            if shock_detected:
                localization_error = abs(observed_shock_position - exact_shock_position)
        snapshot_zero_field = bool(float(np.max(points)) <= 1e-7)
        per_snapshot.append(
            {
                "time": float(time_value),
                "absolute_l1_error": absolute_l1,
                "relative_l1_error": absolute_l1 / max(denominator, floor),
                "predicted_domain_mass": predicted_mass,
                "exact_domain_mass": truth_mass,
                "relative_mass_error": relative_mass_error,
                "exact_shock_position": exact_shock_position,
                "observed_shock_position": observed_shock_position,
                "shock_localization_absolute_error": localization_error,
                "shock_detected": shock_detected,
                "zero_field_collapse": snapshot_zero_field,
                "density_minimum": float(np.min(points)),
                "density_maximum": float(np.max(points)),
            }
        )
        point_values.append(points.reshape(-1))
    values = np.concatenate(point_values)
    nonfinite = int(np.count_nonzero(~np.isfinite(values)))
    tolerance = float(evaluation["density_domain_tolerance"])
    domain_violations = int(
        np.count_nonzero(
            (values < -tolerance)
            | (values > experiment.source_contract.jam_density + tolerance)
        )
    )
    positive = [row for row in per_snapshot if row["time"] > 0.0]
    t0 = next(row for row in per_snapshot if row["time"] == 0.0)
    zero_field_summary = _zero_field_summary(per_snapshot)
    positive_time_zero_field = zero_field_summary["any_positive_time"]
    zero_field = zero_field_summary["any_snapshot"]
    technical = nonfinite == 0 and domain_violations == 0 and not zero_field
    execution["state_evaluation_count"] += 1
    execution["state_metric_network_point_evaluations"] += int(values.size)
    nu = _global_nu(torch_module, eta)
    return {
        "state_name": state_name,
        "technical_valid": technical,
        "nonfinite_value_count": nonfinite,
        "density_domain_violation_count": domain_violations,
        "zero_field_collapse": zero_field,
        "positive_time_zero_field_collapse": positive_time_zero_field,
        "evaluated_density_minimum": float(np.min(values)),
        "evaluated_density_maximum": float(np.max(values)),
        "global_artificial_viscosity": (
            None if nu is None else _finite_scalar(torch_module, nu, name="nu")
        ),
        "t0": {
            "relative_l1_error": t0["relative_l1_error"],
            "relative_mass_error": t0["relative_mass_error"],
        },
        "positive_time": {
            "mean_relative_l1_error": float(
                np.mean([row["relative_l1_error"] for row in positive])
            ),
            "mean_relative_mass_error": float(
                np.mean([row["relative_mass_error"] for row in positive])
            ),
            "shock_detection_count": int(
                sum(bool(row["shock_detected"]) for row in positive)
            ),
            "shock_evaluation_count": (
                len(positive)
                if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}
                else 0
            ),
        },
        "per_snapshot": per_snapshot,
    }


def _train_one(
    *,
    torch_module: Any,
    experiment: StrongComparatorQualification,
    scenario: AdapterScenario,
    method_id: str,
    seed: int,
    device: Any,
    execution: dict[str, int],
    log: Any,
) -> dict[str, Any]:
    _reset_torch_seed(torch_module, seed)
    model = _build_model(torch_module, experiment, device)
    eta = None
    if method_id == GLOBAL_AV_METHOD:
        initial_nu = float(experiment.document["methods"][method_id]["initial_nu"])
        eta = torch_module.nn.Parameter(
            torch_module.tensor(
                inverse_softplus(initial_nu), dtype=torch_module.float64, device=device
            )
        )
    train_arrays, validation_arrays = _sample_arrays(experiment, scenario, seed)
    train_tensors = _tensor_bundle(torch_module, train_arrays, device)
    validation_tensors = _tensor_bundle(torch_module, validation_arrays, device)
    parameters = list(model.parameters()) + ([] if eta is None else [eta])
    optimizer = torch_module.optim.Adam(
        parameters,
        lr=float(experiment.document["shared_training"]["learning_rate"]),
    )
    steps = int(experiment.document["shared_training"]["optimizer_steps"])
    validation_interval = int(experiment.document["validation"]["validation_every_steps"])
    points_per_loss = (
        int(experiment.document["shared_training"]["initial_condition_cells"])
        * int(experiment.document["shared_training"]["initial_condition_quadrature_order"])
        + 2 * int(experiment.document["shared_training"]["boundary_time_points_per_side"])
        + int(experiment.document["shared_training"]["interior_points"])
    )
    best: dict[str, Any] | None = None
    first_training: dict[str, Any] | None = None
    final_training: dict[str, Any] | None = None
    started = time.perf_counter()

    def validate(step: int) -> None:
        nonlocal best
        components = _loss_components(
            torch_module=torch_module,
            model=model,
            eta=eta,
            tensors=validation_tensors,
            experiment=experiment,
            scenario=scenario,
            method_id=method_id,
        )
        record = _component_record(torch_module, components)
        execution["validation_calls"] += 1
        execution["validation_network_point_evaluations"] += points_per_loss
        _log(
            log,
            "VALIDATION_COMPLETED",
            scenario_id=scenario.scenario_id,
            method_id=method_id,
            seed=seed,
            optimizer_step=step,
            validation_loss=record["total"],
            global_artificial_viscosity=record["nu"],
        )
        if best is None or float(record["total"]) < float(best["validation_loss"]):
            best = {
                "step": step,
                "validation_loss": record["total"],
                "validation_components": record,
                "state": capture_complete_state(model, eta),
            }

    validate(0)
    model.train()
    for step in range(1, steps + 1):
        optimizer.zero_grad(set_to_none=True)
        components = _loss_components(
            torch_module=torch_module,
            model=model,
            eta=eta,
            tensors=train_tensors,
            experiment=experiment,
            scenario=scenario,
            method_id=method_id,
        )
        record = _component_record(torch_module, components)
        components["total"].backward()
        gradients = [parameter.grad for parameter in parameters]
        if any(gradient is None for gradient in gradients):
            raise StrongComparatorQualificationError("a trainable parameter has no gradient")
        flat_gradient = torch_module.cat(
            [gradient.detach().reshape(-1) for gradient in gradients]
        )
        if not bool(torch_module.isfinite(flat_gradient).all().item()):
            raise StrongComparatorQualificationError("training gradient is non-finite")
        optimizer.step()
        execution["optimizer_steps"] += 1
        execution["backward_passes"] += 1
        execution["training_network_point_evaluations"] += points_per_loss
        flat_parameters = torch_module.cat(
            [parameter.detach().reshape(-1) for parameter in parameters]
        )
        if not bool(torch_module.isfinite(flat_parameters).all().item()):
            raise StrongComparatorQualificationError("optimizer produced a non-finite parameter")
        if first_training is None:
            first_training = record
        final_training = record
        if step % validation_interval == 0:
            validate(step)
    if best is None or first_training is None or final_training is None:
        raise StrongComparatorQualificationError("training did not produce a complete state")

    terminal = _evaluate_state(
        torch_module=torch_module,
        model=model,
        eta=eta,
        experiment=experiment,
        scenario=scenario,
        device=device,
        state_name="TERMINAL_OPTIMIZER_STATE",
        execution=execution,
    )
    restore_complete_state(model, eta, best["state"])
    best_metrics = _evaluate_state(
        torch_module=torch_module,
        model=model,
        eta=eta,
        experiment=experiment,
        scenario=scenario,
        device=device,
        state_name="BEST_VALIDATION_STATE",
        execution=execution,
    )
    elapsed = time.perf_counter() - started
    return {
        "scenario_id": scenario.scenario_id,
        "family": scenario.family,
        "method_id": method_id,
        "seed": seed,
        "base_seed": scenario.seed,
        "seed_offset": seed - scenario.seed,
        "technical_success": bool(terminal["technical_valid"] and best_metrics["technical_valid"]),
        "optimizer_steps": steps,
        "backward_passes": steps,
        "parameter_count": int(sum(parameter.numel() for parameter in parameters)),
        "first_training_components": first_training,
        "final_training_components": final_training,
        "best_validation_step": int(best["step"]),
        "best_validation_loss": float(best["validation_loss"]),
        "best_validation_components": best["validation_components"],
        "evaluation_order": ["TERMINAL_OPTIMIZER_STATE", "BEST_VALIDATION_STATE"],
        "states": {
            "TERMINAL_OPTIMIZER_STATE": terminal,
            "BEST_VALIDATION_STATE": best_metrics,
        },
        "wall_seconds": elapsed,
    }


def _godunov_flux(
    contract: SourceAdapterContract,
    left: np.ndarray,
    right: np.ndarray,
) -> np.ndarray:
    capacity = (
        contract.free_flow_speed
        * contract.congestion_wave_speed
        * contract.jam_density
        / (contract.free_flow_speed + contract.congestion_wave_speed)
    )
    demand = np.minimum(contract.free_flow_speed * left, capacity)
    supply = np.minimum(capacity, contract.congestion_wave_speed * (contract.jam_density - right))
    return np.minimum(demand, supply)


def _validate_fvm_density(
    density: Any,
    contract: SourceAdapterContract,
    cell_count: int,
) -> np.ndarray:
    values = np.asarray(density, dtype=np.float64)
    if values.shape != (cell_count,):
        raise StrongComparatorQualificationError(
            "finite-volume density has an unexpected shape"
        )
    if not np.all(np.isfinite(values)):
        raise StrongComparatorQualificationError("finite-volume density is non-finite")
    if (
        float(np.min(values)) < -1e-10
        or float(np.max(values)) > contract.jam_density + 1e-10
    ):
        raise StrongComparatorQualificationError(
            "finite-volume density left the invariant domain"
        )
    return values


def _validated_fvm_relative_l1(
    density: Any,
    exact_density: Any,
    *,
    dx: float,
    denominator_floor: float,
    maximum_relative_l1_error: float,
) -> float:
    observed = np.asarray(density, dtype=np.float64)
    exact = np.asarray(exact_density, dtype=np.float64)
    if observed.shape != exact.shape or observed.ndim != 1:
        raise StrongComparatorQualificationError(
            "finite-volume and analytical reference shapes differ"
        )
    if not np.all(np.isfinite(observed)) or not np.all(np.isfinite(exact)):
        raise StrongComparatorQualificationError(
            "finite-volume reference relative L1 inputs are non-finite"
        )
    absolute_l1 = float(dx * np.sum(np.abs(observed - exact)))
    denominator = float(dx * np.sum(np.abs(exact)))
    relative_l1 = absolute_l1 / max(denominator, denominator_floor)
    if not math.isfinite(relative_l1):
        raise StrongComparatorQualificationError(
            "finite-volume reference relative L1 error is non-finite"
        )
    if relative_l1 > maximum_relative_l1_error:
        raise StrongComparatorQualificationError(
            "finite-volume reference relative L1 error "
            f"{relative_l1} exceeds {maximum_relative_l1_error}"
        )
    return relative_l1


def _solve_fvm_to_time(
    contract: SourceAdapterContract,
    scenario: AdapterScenario,
    target_time: float,
    cell_count: int,
    cfl: float,
) -> tuple[np.ndarray, int]:
    edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    density = exact_riemann_cell_averages(contract, scenario, edges, 0.0)
    dx = 1.0 / cell_count
    maximum_speed = max(contract.free_flow_speed, contract.congestion_wave_speed)
    maximum_dt = cfl * dx / maximum_speed
    elapsed = 0.0
    steps = 0
    while elapsed < target_time - 1e-15:
        dt = min(maximum_dt, target_time - elapsed)
        left = np.concatenate(([scenario.left_density], density))
        right = np.concatenate((density, [scenario.right_density]))
        interface_flux = _godunov_flux(contract, left, right)
        density = density - (dt / dx) * (interface_flux[1:] - interface_flux[:-1])
        elapsed += dt
        steps += 1
    return _validate_fvm_density(density, contract, cell_count), steps


def _run_logged_fvm_call(
    *,
    solver: Callable[..., tuple[np.ndarray, int]],
    log: Any,
    contract: SourceAdapterContract,
    scenario: AdapterScenario,
    target_time: float,
    cell_count: int,
    cfl: float,
) -> tuple[np.ndarray, int]:
    _log(
        log,
        "FINITE_VOLUME_CALL_STARTED",
        scenario_id=scenario.scenario_id,
        target_time=target_time,
        space_cells=cell_count,
        cfl=cfl,
    )
    try:
        density, steps = solver(contract, scenario, target_time, cell_count, cfl)
    except Exception as error:
        _log(
            log,
            "FINITE_VOLUME_CALL_FAILED",
            scenario_id=scenario.scenario_id,
            target_time=target_time,
            error_type=type(error).__name__,
            error_message=str(error),
        )
        raise
    _log(
        log,
        "FINITE_VOLUME_CALL_COMPLETED",
        scenario_id=scenario.scenario_id,
        target_time=target_time,
        time_steps=steps,
        cell_updates=steps * cell_count,
    )
    return density, steps


def _run_fvm_references(
    experiment: StrongComparatorQualification,
    execution: dict[str, int],
    log: Any,
) -> list[dict[str, Any]]:
    config = experiment.document["finite_volume_reference"]
    cell_count = int(config["space_cells"])
    cfl = float(config["cfl"])
    maximum_relative_l1_error = float(config["maximum_relative_l1_error"])
    edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    dx = 1.0 / cell_count
    floor = float(experiment.document["evaluation"]["relative_error_denominator_floor"])
    results: list[dict[str, Any]] = []
    for scenario in experiment.scenarios:
        scenario_records: list[dict[str, Any]] = []
        try:
            for target_time in experiment.snapshot_times:
                if target_time <= 0.0:
                    continue
                density, steps = _run_logged_fvm_call(
                    solver=_solve_fvm_to_time,
                    log=log,
                    contract=experiment.source_contract,
                    scenario=scenario,
                    target_time=target_time,
                    cell_count=cell_count,
                    cfl=cfl,
                )
                execution["finite_volume_solver_calls"] += 1
                execution["finite_volume_time_steps"] += steps
                execution["finite_volume_cell_updates"] += steps * cell_count
                _assert_fvm_budget(experiment, execution, require_complete=False)
                truth = exact_riemann_cell_averages(
                    experiment.source_contract, scenario, edges, target_time
                )
                relative_l1 = _validated_fvm_relative_l1(
                    density,
                    truth,
                    dx=dx,
                    denominator_floor=floor,
                    maximum_relative_l1_error=maximum_relative_l1_error,
                )
                scenario_records.append(
                    {
                        "target_time": target_time,
                        "time_steps": steps,
                        "cell_updates": steps * cell_count,
                        "relative_l1_error": relative_l1,
                    }
                )
        except Exception as error:
            _log(
                log,
                "FINITE_VOLUME_REFERENCE_FAILED",
                scenario_id=scenario.scenario_id,
                error_type=type(error).__name__,
                error_message=str(error),
            )
            raise
        _log(
            log,
            "FINITE_VOLUME_REFERENCE_COMPLETED",
            scenario_id=scenario.scenario_id,
            solver_calls=len(scenario_records),
            time_steps=sum(row["time_steps"] for row in scenario_records),
        )
        results.append(
            {
                "scenario_id": scenario.scenario_id,
                "family": scenario.family,
                "space_cells": cell_count,
                "cfl": cfl,
                "target_time_runs": scenario_records,
            }
        )
    _assert_fvm_budget(experiment, execution, require_complete=True)
    return results


def _median(values: list[float]) -> float:
    if not values:
        raise StrongComparatorQualificationError("cannot take a median of no values")
    return float(np.median(np.asarray(values, dtype=np.float64)))


def qualify_results(
    experiment: StrongComparatorQualification,
    runs: list[dict[str, Any]],
) -> dict[str, Any]:
    expected_keys = {
        (scenario.scenario_id, method, seed)
        for scenario in experiment.scenarios
        for method in METHOD_ORDER
        for seed in experiment.seeds(scenario)
    }
    observed_keys = {
        (row["scenario_id"], row["method_id"], int(row["seed"])) for row in runs
    }
    if observed_keys != expected_keys or len(runs) != len(expected_keys):
        raise StrongComparatorQualificationError("qualification run membership is incomplete")
    qualification = experiment.document["qualification"]
    all_technical = all(bool(row["technical_success"]) for row in runs)
    method_all_technical = {
        method: all(
            bool(row["technical_success"])
            for row in runs
            if row["method_id"] == method
        )
        for method in METHOD_ORDER
    }
    scenario_summaries: dict[str, dict[str, Any]] = {method: {} for method in METHOD_ORDER}
    eligible: dict[str, bool] = {}
    for method in METHOD_ORDER:
        method_eligible = method_all_technical[method]
        for scenario in experiment.scenarios:
            rows = [
                row
                for row in runs
                if row["method_id"] == method and row["scenario_id"] == scenario.scenario_id
            ]
            best_states = [row["states"]["BEST_VALIDATION_STATE"] for row in rows]
            l1_values = [
                float(state["positive_time"]["mean_relative_l1_error"])
                for state in best_states
            ]
            mass_values = [
                float(state["positive_time"]["mean_relative_mass_error"])
                for state in best_states
            ]
            full_detection_rows: list[dict[str, Any]] = []
            localization_errors: list[float] = []
            if scenario.scenario_id in SHOCK_SCENARIO_IDS:
                for state in best_states:
                    positive = [row for row in state["per_snapshot"] if row["time"] > 0.0]
                    if len(positive) == 2 and all(bool(row["shock_detected"]) for row in positive):
                        full_detection_rows.append(state)
                        localization_errors.extend(
                            float(row["shock_localization_absolute_error"])
                            for row in positive
                        )
            median_l1 = _median(l1_values)
            median_mass = _median(mass_values)
            median_localization = (
                _median(localization_errors) if localization_errors else None
            )
            threshold = (
                float(
                    qualification[
                        "maximum_four_seed_median_best_positive_time_relative_l1_shock"
                    ]
                )
                if scenario.scenario_id in SHOCK_SCENARIO_IDS
                else float(
                    qualification[
                        "maximum_four_seed_median_best_positive_time_relative_l1_rarefaction"
                    ]
                )
            )
            mass_threshold = float(
                qualification[
                    "maximum_four_seed_median_best_positive_time_relative_mass_error"
                ]
            )
            individual_threshold_pass_count = sum(
                l1_value <= threshold and mass_value <= mass_threshold
                for l1_value, mass_value in zip(l1_values, mass_values, strict=True)
            )
            checks = {
                "all_four_runs_technical": all(bool(row["technical_success"]) for row in rows),
                "median_best_positive_time_relative_l1_within_threshold": median_l1 <= threshold,
                "median_best_positive_time_relative_mass_error_within_threshold": (
                    median_mass <= mass_threshold
                ),
                "minimum_individual_seed_threshold_passes_met": (
                    individual_threshold_pass_count
                    >= int(
                        qualification[
                            "minimum_individual_threshold_passing_seeds_per_method_scenario"
                        ]
                    )
                ),
                "minimum_full_two_time_detection_seeds_met": (
                    len(full_detection_rows) >= 3
                    if scenario.scenario_id in SHOCK_SCENARIO_IDS
                    else None
                ),
                "median_detected_localization_within_threshold": (
                    median_localization is not None and median_localization <= 0.02
                    if scenario.scenario_id in SHOCK_SCENARIO_IDS
                    else None
                ),
            }
            scenario_pass = all(
                value for value in checks.values() if value is not None
            )
            method_eligible = method_eligible and scenario_pass
            scenario_summaries[method][scenario.scenario_id] = {
                "family": scenario.family,
                "four_seed_median_best_positive_time_relative_l1": median_l1,
                "four_seed_median_best_positive_time_relative_mass_error": median_mass,
                "individual_seed_threshold_pass_count": individual_threshold_pass_count,
                "full_two_time_shock_detection_seed_count": (
                    len(full_detection_rows)
                    if scenario.scenario_id in SHOCK_SCENARIO_IDS
                    else None
                ),
                "median_detected_shock_localization_absolute_error": median_localization,
                "checks": checks,
                "eligible": scenario_pass,
            }
        eligible[method] = method_eligible

    aggregate = {
        method: _median(
            [
                float(
                    scenario_summaries[method][scenario_id][
                        "four_seed_median_best_positive_time_relative_l1"
                    ]
                )
                for scenario_id in SCENARIO_IDS
            ]
        )
        for method in METHOD_ORDER
    }
    run_lookup = {
        (row["scenario_id"], int(row["seed"]), row["method_id"]): row for row in runs
    }
    shock_pair_wins = 0
    for scenario in experiment.scenarios:
        if scenario.scenario_id not in SHOCK_SCENARIO_IDS:
            continue
        for seed in experiment.seeds(scenario):
            gav = run_lookup[(scenario.scenario_id, seed, GLOBAL_AV_METHOD)]["states"][
                "BEST_VALIDATION_STATE"
            ]["positive_time"]["mean_relative_l1_error"]
            inviscid = run_lookup[(scenario.scenario_id, seed, INVISCID_METHOD)]["states"][
                "BEST_VALIDATION_STATE"
            ]["positive_time"]["mean_relative_l1_error"]
            shock_pair_wins += int(float(gav) < float(inviscid))
    rarefaction_degradation: dict[str, float] = {}
    rarefaction_pass = True
    for scenario_id in RAREFACTION_SCENARIO_IDS:
        gav = float(
            scenario_summaries[GLOBAL_AV_METHOD][scenario_id][
                "four_seed_median_best_positive_time_relative_l1"
            ]
        )
        inviscid = float(
            scenario_summaries[INVISCID_METHOD][scenario_id][
                "four_seed_median_best_positive_time_relative_l1"
            ]
        )
        degradation = (gav - inviscid) / max(inviscid, 1e-14)
        rarefaction_degradation[scenario_id] = degradation
        rarefaction_pass = rarefaction_pass and degradation <= 0.05
    global_av_selection_checks = {
        "eligible": eligible[GLOBAL_AV_METHOD],
        "strictly_lower_equal_scenario_aggregate_median_error_than_inviscid": (
            aggregate[GLOBAL_AV_METHOD] < aggregate[INVISCID_METHOD]
        ),
        "minimum_absolute_equal_scenario_aggregate_median_improvement_met": (
            aggregate[INVISCID_METHOD] - aggregate[GLOBAL_AV_METHOD]
            >= float(
                qualification["global_av_selection"][
                    "minimum_absolute_equal_scenario_aggregate_median_improvement"
                ]
            )
        ),
        "minimum_twelve_of_sixteen_shock_seed_pair_wins": shock_pair_wins >= 12,
        "each_rarefaction_scenario_median_degradation_at_most_five_percent": (
            rarefaction_pass
        ),
    }
    if all(global_av_selection_checks.values()):
        selected = GLOBAL_AV_METHOD
        status = SUCCESS_STATUS
    elif eligible[INVISCID_METHOD]:
        selected = INVISCID_METHOD
        status = SUCCESS_STATUS
    else:
        selected = None
        status = NEGATIVE_STATUS
    return {
        "status": status,
        "selected_method": selected,
        "all_runs_technical": all_technical,
        "method_all_runs_technical": method_all_technical,
        "method_eligible": eligible,
        "scenario_summaries": scenario_summaries,
        "equal_scenario_aggregate_median_best_positive_time_relative_l1": aggregate,
        "global_av_selection": {
            "checks": global_av_selection_checks,
            "shock_seed_pair_wins": shock_pair_wins,
            "shock_seed_pair_count": 16,
            "absolute_equal_scenario_aggregate_median_improvement": (
                aggregate[INVISCID_METHOD] - aggregate[GLOBAL_AV_METHOD]
            ),
            "rarefaction_scenario_median_degradation_fraction": rarefaction_degradation,
        },
        "authorization": {
            "gp1": False,
            "holdout": False,
            "we_pinn": False,
            "discontinuous_flux": False,
            "city_scale": False,
            "publication": False,
        },
    }


def _empty_execution() -> dict[str, int]:
    return {
        "optimizer_steps": 0,
        "backward_passes": 0,
        "training_network_point_evaluations": 0,
        "validation_calls": 0,
        "validation_network_point_evaluations": 0,
        "state_evaluation_count": 0,
        "state_metric_network_point_evaluations": 0,
        "finite_volume_solver_calls": 0,
        "finite_volume_time_steps": 0,
        "finite_volume_cell_updates": 0,
        "lbfgs_steps": 0,
    }


def _assert_fvm_budget(
    experiment: StrongComparatorQualification,
    execution: dict[str, int],
    *,
    require_complete: bool,
) -> None:
    budget = experiment.document["budget"]
    planned_calls = int(budget["finite_volume_solver_calls"])
    if execution["finite_volume_solver_calls"] > planned_calls:
        raise StrongComparatorQualificationError(
            "actual finite_volume_solver_calls exceeds the planned count"
        )
    if require_complete and execution["finite_volume_solver_calls"] != planned_calls:
        raise StrongComparatorQualificationError(
            "actual finite_volume_solver_calls differs from the planned count"
        )
    for actual_key, ceiling_key in (
        ("finite_volume_time_steps", "finite_volume_time_step_ceiling"),
        ("finite_volume_cell_updates", "finite_volume_cell_update_ceiling"),
    ):
        if execution[actual_key] > int(budget[ceiling_key]):
            raise StrongComparatorQualificationError(
                f"actual {actual_key} exceeds {ceiling_key}"
            )


def _assert_actual_budget(
    experiment: StrongComparatorQualification,
    execution: dict[str, int],
) -> None:
    budget = experiment.document["budget"]
    for key in (
        "optimizer_steps",
        "backward_passes",
        "training_network_point_evaluations",
        "validation_calls",
        "validation_network_point_evaluations",
        "state_evaluation_count",
        "state_metric_network_point_evaluations",
        "lbfgs_steps",
    ):
        if execution[key] != int(budget[key]):
            raise StrongComparatorQualificationError(
                f"actual {key}={execution[key]} differs from planned {budget[key]}"
            )
    _assert_fvm_budget(experiment, execution, require_complete=True)
    neural_total = (
        execution["training_network_point_evaluations"]
        + execution["validation_network_point_evaluations"]
        + execution["state_metric_network_point_evaluations"]
    )
    if neural_total != int(budget["all_neural_network_point_evaluations"]):
        raise StrongComparatorQualificationError("actual all-neural point budget changed")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(json.dumps({"time_utc": _utc_now(), "event": event, **fields}, sort_keys=True))
    handle.write("\n")
    handle.flush()


def _write_json_exclusive(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def run_strong_comparator_qualification(
    *,
    config_path: str | Path,
    source_contract_path: str | Path,
    project_native_profile_path: str | Path,
    output_dir: str | Path,
    device_text: str,
    project_revision: str,
    numpy_module: Any,
    torch_module: Any,
) -> dict[str, Any]:
    revision = require_project_revision(project_revision)
    experiment = load_strong_comparator_qualification(
        config_path, source_contract_path, project_native_profile_path
    )
    required_environment = experiment.document["runtime"]["required_prelaunch_environment"]
    for name, expected in required_environment.items():
        if os.environ.get(name) != expected:
            raise StrongComparatorQualificationError(
                f"prelaunch environment {name} must equal {expected!r}"
            )
    if not device_text.startswith("cuda"):
        raise StrongComparatorQualificationError("qualification requires a CUDA device")
    device = torch_module.device(device_text)
    if device.type != "cuda" or not torch_module.cuda.is_available():
        raise StrongComparatorQualificationError(f"CUDA device {device_text!r} is unavailable")
    if device.index is not None and device.index >= torch_module.cuda.device_count():
        raise StrongComparatorQualificationError(f"CUDA device {device_text!r} is unavailable")
    torch_module.set_default_dtype(torch_module.float64)
    torch_module.use_deterministic_algorithms(True)

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=False)
    log_path = destination / "run.log"
    summary_path = destination / "run-summary.json"
    execution = _empty_execution()
    started = time.perf_counter()
    runs: list[dict[str, Any]] = []
    with log_path.open("x", encoding="utf-8", newline="\n") as log:
        _log(
            log,
            "QUALIFICATION_STARTED",
            project_revision=revision,
            runner_revision=RUNNER_REVISION,
            device=device_text,
        )
        fvm_results = _run_fvm_references(experiment, execution, log)
        for scenario in experiment.scenarios:
            for seed in experiment.seeds(scenario):
                for method_id in METHOD_ORDER:
                    _log(
                        log,
                        "NEURAL_RUN_STARTED",
                        scenario_id=scenario.scenario_id,
                        method_id=method_id,
                        seed=seed,
                    )
                    try:
                        result = _train_one(
                            torch_module=torch_module,
                            experiment=experiment,
                            scenario=scenario,
                            method_id=method_id,
                            seed=seed,
                            device=device,
                            execution=execution,
                            log=log,
                        )
                    except Exception as error:
                        _log(
                            log,
                            "NEURAL_RUN_FAILED",
                            scenario_id=scenario.scenario_id,
                            method_id=method_id,
                            seed=seed,
                            error_type=type(error).__name__,
                            error_message=str(error),
                        )
                        raise
                    runs.append(result)
                    _log(
                        log,
                        "NEURAL_RUN_COMPLETED",
                        scenario_id=scenario.scenario_id,
                        method_id=method_id,
                        seed=seed,
                        technical_success=result["technical_success"],
                    )
        _assert_actual_budget(experiment, execution)
        qualification = qualify_results(experiment, runs)
        elapsed = time.perf_counter() - started
        properties = torch_module.cuda.get_device_properties(device)
        summary = {
            "schema_version": SCHEMA_VERSION,
            "experiment_id": experiment.document["experiment_id"],
            "status": qualification["status"],
            "project_revision": revision,
            "runner_revision": RUNNER_REVISION,
            "completed_at_utc": _utc_now(),
            "runtime": {
                "python": __import__("platform").python_version(),
                "numpy": str(numpy_module.__version__),
                "torch": str(torch_module.__version__),
                "device": str(device),
                "accelerator": properties.name,
                "accelerator_total_memory_bytes": int(properties.total_memory),
                "cuda_runtime": str(torch_module.version.cuda),
                "deterministic_algorithms": bool(
                    torch_module.are_deterministic_algorithms_enabled()
                ),
                "required_prelaunch_environment": {
                    name: os.environ.get(name) for name in required_environment
                },
            },
            "wall_seconds": elapsed,
            "scenario_ids": list(SCENARIO_IDS),
            "method_order": list(METHOD_ORDER),
            "seed_offsets": list(SEED_OFFSETS),
            "budget": {
                "planned": experiment.document["budget"],
                "actual": execution,
                "actual_all_neural_network_point_evaluations": (
                    execution["training_network_point_evaluations"]
                    + execution["validation_network_point_evaluations"]
                    + execution["state_metric_network_point_evaluations"]
                ),
            },
            "finite_volume_references": fvm_results,
            "runs": runs,
            "qualification": qualification,
            "claim_boundary": experiment.document["claim_boundary"],
        }
        _write_json_exclusive(summary_path, summary)
        _log(
            log,
            "QUALIFICATION_COMPLETED",
            status=qualification["status"],
            selected_method=qualification["selected_method"],
        )
    produced = {path.name for path in destination.iterdir() if path.is_file()}
    if produced != {"run.log", "run-summary.json"}:
        raise StrongComparatorQualificationError(
            f"unexpected output files: {sorted(produced)}"
        )
    return summary
