"""Prospective six-scenario development runner for homogeneous triangular LWR.

The command-line entry point imports this module only after it has enforced the
Linux-server acknowledgement.  Training kernels, architectures, grids,
quadrature, normalization, augmented-Lagrangian state, early stopping and the
finite-volume solver are imported directly from the pinned WE-PINNs checkout.
This module supplies experiment orchestration and traffic-specific evaluation.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import UTC, datetime
import importlib
import json
import math
from pathlib import Path
import platform
import time
from types import ModuleType
from typing import Any, Callable

import numpy as np

from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    AdapterScenario,
    SourceAdapterContract,
    load_source_adapter_contract,
    stage_a_budget,
)
from cascade_pinn.pinn_lwr_wepinn_source_parity_preflight_v01 import (
    EXPECTED_UPSTREAM_MODULES,
    HomogeneousTriangularLWRProblem,
    SourceParityPreflightError,
    UpstreamBindings,
    _configure_torch,
    _module_origin,
    import_upstream_bindings,
    inspect_upstream_checkout,
)


SERVER_ACK = "RUN_PINN_LWR_WEPINN_STAGE_A_DEVELOPMENT_ON_DECLARED_LINUX_SERVER"
SUCCESS_STATUS = "SOURCE_ADAPTER_DEVELOPMENT_COMPLETED"
FAILURE_STATUS = "SOURCE_ADAPTER_DEVELOPMENT_FAILED"
WE_METHOD = "WE_PINN_LWR_SOURCE_ADAPTER"
STANDARD_METHOD = "STANDARD_PINN_LWR_SOURCE_ADAPTER"
METHOD_ORDER = (WE_METHOD, STANDARD_METHOD)
WE_POINTS_PER_LOSS_CALL = 121_920
STANDARD_POINTS_PER_LOSS_CALL = 4_520
METRIC_POINTS_PER_METHOD_SCENARIO = 1_500


class StageADevelopmentError(RuntimeError):
    """Raised when source identity, execution, or numerical checks fail."""


@dataclass(frozen=True)
class StageAExperiment:
    document: dict[str, Any]
    source_contract: SourceAdapterContract
    snapshot_times: tuple[float, ...]
    evaluation_grid_size: int
    l1_floor: float
    shock_jump_fraction: float


@dataclass(frozen=True)
class ExtendedUpstreamBindings:
    base: UpstreamBindings
    prepare_structured_grid: Callable[..., Any]
    sample_interior: Callable[..., Any]
    sample_ic: Callable[..., Any]
    pde_residual: Callable[..., Any]
    compute_bc_loss: Callable[..., Any]
    EarlyStopper: type
    run_fvm: Callable[..., Any]
    module_origins: dict[str, str]


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise StageADevelopmentError(f"{key} must be an object")
    return value


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise StageADevelopmentError(f"{name} must equal {expected!r}")


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StageADevelopmentError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0.0):
        raise StageADevelopmentError(
            f"{name} must be finite" + (" and positive" if positive else "")
        )
    return result


def _positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise StageADevelopmentError(f"{name} must be a positive integer")
    return value


def load_stage_a_experiment(
    path: str | Path,
    source_contract: SourceAdapterContract,
) -> StageAExperiment:
    """Load the prospective run contract and reconcile it with the source adapter."""

    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise StageADevelopmentError("experiment config root must be an object")
    _exact(
        document.get("schema_version"),
        "PINN-LWR-WEPINN-STAGE-A-DEVELOPMENT-v0.1",
        name="schema_version",
    )
    _exact(
        document.get("experiment_id"),
        "PINN-LWR-WEPINN-STAGE-A-DEVELOPMENT-v0.1",
        name="experiment_id",
    )
    _exact(document.get("status"), "PROSPECTIVE_NOT_EXECUTED", name="status")
    _exact(
        document.get("scope"),
        "HOMOGENEOUS_TRIANGULAR_LWR_SIX_SCENARIO_DEVELOPMENT_ONLY",
        name="scope",
    )
    _exact(
        document.get("source_adapter_schema"),
        source_contract.document["schema_version"],
        name="source_adapter_schema",
    )
    _exact(document.get("method_order"), list(METHOD_ORDER), name="method_order")

    required = _mapping(document, "required_preflight")
    for key, expected in {
        "schema_version": "PINN-LWR-WEPINN-SOURCE-PARITY-PREFLIGHT-v0.1",
        "status": "SOURCE_PARITY_PREFLIGHT_PASSED",
        "scenario_id": "LWR-SF-A01",
        "optimizer_steps": 2,
        "network_point_evaluations": 126_440,
    }.items():
        _exact(required.get(key), expected, name=f"required_preflight.{key}")

    source_profile = source_contract.document["preserved_upstream_profile"]
    source_optimization = source_profile["optimization"]
    training = _mapping(document, "training")
    for key, expected in {
        "adam_step_ceiling_per_method_scenario": source_optimization["adam_steps"],
        "cosine_scheduler_steps_with_optimizer": True,
        "gradient_clip_norm": source_optimization["gradient_clip_norm"],
        "lbfgs_enabled": False,
        "early_stopping_enabled": source_optimization["early_stopping"],
        "early_stopping_patience": source_optimization["early_stopping_patience"],
        "validation_every_steps": source_optimization["validation_every_steps"],
        "best_weight_restoration": True,
        "seed_policy": "RESET_ONCE_PER_SCENARIO_THEN_RUN_FIXED_METHOD_ORDER",
    }.items():
        _exact(training.get(key), expected, name=f"training.{key}")

    evaluation = _mapping(document, "evaluation")
    snapshot_rows = evaluation.get("snapshot_times")
    if not isinstance(snapshot_rows, list):
        raise StageADevelopmentError("evaluation.snapshot_times must be an array")
    snapshot_times = tuple(
        _finite(value, name=f"snapshot_times[{index}]")
        for index, value in enumerate(snapshot_rows)
    )
    if snapshot_times != (0.0, 0.12, 0.24):
        raise StageADevelopmentError("snapshot_times must remain (0, 0.12, 0.24)")
    evaluation_grid_size = _positive_int(
        evaluation.get("pointwise_grid_size"), name="evaluation.pointwise_grid_size"
    )
    _exact(evaluation_grid_size, 500, name="evaluation.pointwise_grid_size")
    _exact(
        evaluation.get("finite_volume_snapshot_alignment"),
        "SEPARATE_UPSTREAM_RUN_PER_POSITIVE_SNAPSHOT_AS_FINAL_TIME",
        name="evaluation.finite_volume_snapshot_alignment",
    )
    l1_floor = _finite(
        evaluation.get("relative_l1_denominator_floor"),
        name="evaluation.relative_l1_denominator_floor",
        positive=True,
    )
    _exact(l1_floor, 1e-14, name="evaluation.relative_l1_denominator_floor")
    shock_fraction = _finite(
        evaluation.get("shock_minimum_resolved_jump_fraction"),
        name="evaluation.shock_minimum_resolved_jump_fraction",
        positive=True,
    )
    if shock_fraction > 1.0:
        raise StageADevelopmentError("shock jump fraction must not exceed one")
    _exact(shock_fraction, 0.5, name="evaluation.shock_minimum_resolved_jump_fraction")
    _exact(
        evaluation.get("neural_metrics"),
        [
            "RELATIVE_L1_VS_ANALYTIC_RIEMANN",
            "ABSOLUTE_L1_VS_ANALYTIC_RIEMANN",
            "ABSOLUTE_DOMAIN_MASS_ERROR",
            "SHOCK_LOCALIZATION_ABSOLUTE_ERROR_WHERE_DEFINED",
        ],
        name="evaluation.neural_metrics",
    )
    _exact(
        evaluation.get("finite_volume_metrics"),
        [
            "RELATIVE_L1_OF_CELL_AVERAGES_VS_ANALYTIC_RIEMANN",
            "ABSOLUTE_DOMAIN_MASS_ERROR",
            "SHOCK_LOCALIZATION_ABSOLUTE_ERROR_WHERE_DEFINED",
        ],
        name="evaluation.finite_volume_metrics",
    )
    _exact(
        evaluation.get("source_faithful_diagnostics"),
        {
            WE_METHOD: [
                "HELD_OUT_STRUCTURED_GRID_WEAK_CONSERVATION_LOSS",
                "HELD_OUT_STRUCTURED_GRID_KRUZKOV_ENTROPY_LOSS",
                "SHARED_BOUNDARY_QUADRATURE_LOSS",
                "HARD_INITIAL_CONDITION_STRUCTURAL_ZERO_LOSS",
            ],
            STANDARD_METHOD: [
                "HELD_OUT_FIXED_INTERIOR_STRONG_PDE_RESIDUAL_LOSS",
                "HELD_OUT_FIXED_INITIAL_SAMPLE_LOSS",
                "SHARED_BOUNDARY_QUADRATURE_LOSS",
            ],
        },
        name="evaluation.source_faithful_diagnostics",
    )

    source_budget = stage_a_budget(source_contract)
    budget = _mapping(document, "budget")
    finite_volume = source_profile["finite_volume_reference"]
    fv_cells = int(finite_volume["space_cells"])
    fv_cfl = float(finite_volume["cfl"])
    domain = source_contract.document["problem"]["domain"]
    fv_dx = (float(domain["x_max"]) - float(domain["x_min"])) / fv_cells
    positive_snapshot_times = [value for value in snapshot_times if value > 0.0]
    fv_steps_per_scenario = sum(
        math.ceil(
            value
            * max(source_contract.free_flow_speed, source_contract.congestion_wave_speed)
            / (fv_cfl * fv_dx)
        )
        for value in positive_snapshot_times
    )
    fv_solver_calls = len(source_contract.scenarios) * len(positive_snapshot_times)
    fv_time_steps = len(source_contract.scenarios) * fv_steps_per_scenario
    expected_budget = {
        "preflight_optimizer_steps_excluded_from_development": 2,
        "development_optimizer_step_ceiling": source_budget["development_optimizer_steps"],
        "equal_optimizer_step_ceiling_across_neural_methods": True,
        "equal_network_point_evaluations_across_neural_methods": False,
        "we_training_network_point_ceiling": source_budget[
            "weak_training_network_point_evaluations"
        ],
        "standard_training_network_point_ceiling": source_budget[
            "strong_training_network_point_evaluations"
        ],
        "we_validation_network_point_ceiling": source_budget[
            "weak_validation_network_point_evaluations"
        ],
        "standard_validation_network_point_ceiling": source_budget[
            "strong_validation_network_point_evaluations"
        ],
        "metric_network_point_evaluations": 18_000,
        "all_development_neural_point_ceiling": (
            source_budget["maximum_all_neural_network_point_evaluations"]
            - source_budget["weak_preflight_network_point_evaluations"]
            - source_budget["strong_preflight_network_point_evaluations"]
            + 18_000
        ),
        "finite_volume_space_cells": fv_cells,
        "finite_volume_cfl": fv_cfl,
        "finite_volume_solver_call_ceiling": fv_solver_calls,
        "finite_volume_time_step_ceiling": fv_time_steps,
        "finite_volume_cell_update_ceiling": fv_time_steps * fv_cells,
        "analytic_truth_point_evaluations": 9_000,
    }
    for key, expected in expected_budget.items():
        _exact(budget.get(key), expected, name=f"budget.{key}")

    outputs = _mapping(document, "outputs")
    _exact(outputs.get("allowed_files"), ["run.log", "run-summary.json"], name="outputs.allowed_files")
    _exact(outputs.get("save_checkpoints"), False, name="outputs.save_checkpoints")
    _exact(outputs.get("save_field_trajectories"), False, name="outputs.save_field_trajectories")
    _exact(
        outputs.get("log_training_progress_every_steps"),
        source_optimization["validation_every_steps"],
        name="outputs.log_training_progress_every_steps",
    )
    claims = _mapping(document, "claim_boundary")
    _exact(
        claims.get("highest_permitted_success_status"),
        SUCCESS_STATUS,
        name="claim_boundary.highest_permitted_success_status",
    )
    for key in (
        "development_only",
        "gp1_decision_authorized",
        "holdout_claim_authorized",
        "city_scale_pinn_authorized",
        "discontinuous_flux_claim_authorized",
        "publication_claim_authorized",
    ):
        expected = key == "development_only"
        _exact(claims.get(key), expected, name=f"claim_boundary.{key}")
    return StageAExperiment(
        document=document,
        source_contract=source_contract,
        snapshot_times=snapshot_times,
        evaluation_grid_size=evaluation_grid_size,
        l1_floor=l1_floor,
        shock_jump_fraction=shock_fraction,
    )


def validate_source_parity_preflight(
    path: str | Path,
    experiment: StageAExperiment,
) -> dict[str, Any]:
    """Require the successful, bounded source-parity result fixed by the design."""

    summary = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(summary, dict):
        raise StageADevelopmentError("preflight summary root must be an object")
    required = experiment.document["required_preflight"]
    for key in ("schema_version", "status", "scenario_id"):
        _exact(summary.get(key), required[key], name=f"preflight.{key}")
    upstream = _mapping(summary, "upstream")
    _exact(
        upstream.get("head"),
        experiment.source_contract.document["upstream"]["commit"],
        name="preflight.upstream.head",
    )
    _exact(upstream.get("tracked_worktree_clean"), True, name="preflight.upstream.tracked_worktree_clean")
    origins = upstream.get("module_origins")
    if not isinstance(origins, dict) or origins != EXPECTED_UPSTREAM_MODULES:
        raise StageADevelopmentError("preflight upstream module origins changed")
    budget = _mapping(summary, "budget")
    _exact(
        budget.get("actual_optimizer_steps"),
        required["optimizer_steps"],
        name="preflight.actual_optimizer_steps",
    )
    _exact(
        budget.get("actual_network_point_evaluations"),
        required["network_point_evaluations"],
        name="preflight.actual_network_point_evaluations",
    )
    _exact(budget.get("validation_calls"), 0, name="preflight.validation_calls")
    _exact(budget.get("finite_volume_time_steps"), 0, name="preflight.finite_volume_time_steps")
    _exact(budget.get("lbfgs_steps"), 0, name="preflight.lbfgs_steps")
    methods = _mapping(summary, "methods")
    if set(methods) != set(METHOD_ORDER) or len(methods) != len(METHOD_ORDER):
        raise StageADevelopmentError("preflight method membership changed")
    _exact(methods[WE_METHOD].get("optimizer_steps"), 1, name="preflight.WE.optimizer_steps")
    _exact(
        methods[WE_METHOD].get("network_point_evaluations"),
        WE_POINTS_PER_LOSS_CALL,
        name="preflight.WE.network_point_evaluations",
    )
    _exact(methods[STANDARD_METHOD].get("optimizer_steps"), 1, name="preflight.standard.optimizer_steps")
    _exact(
        methods[STANDARD_METHOD].get("network_point_evaluations"),
        STANDARD_POINTS_PER_LOSS_CALL,
        name="preflight.standard.network_point_evaluations",
    )
    return summary


EXTENDED_UPSTREAM_MODULES = {
    "runners.scalar.runner": "runners/scalar/runner.py",
    "problems.scalar.fvm": "problems/scalar/fvm.py",
}


def _checked_module(
    module_name: str,
    upstream_root: Path,
    expected_relative: str,
) -> ModuleType:
    module = importlib.import_module(module_name)
    _module_origin(module, upstream_root, expected_relative)
    return module


def import_extended_upstream_bindings(
    upstream_root: Path,
    base: UpstreamBindings,
) -> ExtendedUpstreamBindings:
    """Bind the remaining official validation, early-stop and FVM objects."""

    grids = _checked_module("runners.scalar.grids", upstream_root, EXPECTED_UPSTREAM_MODULES["runners.scalar.grids"])
    pinn = _checked_module("losses.scalar.pinn", upstream_root, EXPECTED_UPSTREAM_MODULES["losses.scalar.pinn"])
    boundary = _checked_module("losses.scalar.boundary", upstream_root, EXPECTED_UPSTREAM_MODULES["losses.scalar.boundary"])
    runner = _checked_module("runners.scalar.runner", upstream_root, EXTENDED_UPSTREAM_MODULES["runners.scalar.runner"])
    fvm = _checked_module("problems.scalar.fvm", upstream_root, EXTENDED_UPSTREAM_MODULES["problems.scalar.fvm"])
    origins = dict(base.module_origins)
    origins.update(EXTENDED_UPSTREAM_MODULES)
    return ExtendedUpstreamBindings(
        base=base,
        prepare_structured_grid=getattr(grids, "prepare_structured_grid"),
        sample_interior=getattr(pinn, "sample_interior"),
        sample_ic=getattr(pinn, "sample_ic"),
        pde_residual=getattr(pinn, "pde_residual"),
        compute_bc_loss=getattr(boundary, "compute_bc_loss"),
        EarlyStopper=getattr(runner, "EarlyStopper"),
        run_fvm=getattr(fvm, "run_fvm"),
        module_origins=origins,
    )


def triangular_lwr_riemann_state(
    contract: SourceAdapterContract,
    scenario: AdapterScenario,
    x: Any,
    time_value: float,
) -> np.ndarray:
    """Evaluate the exact entropy solution of one fixed triangular-LWR problem."""

    t_value = _finite(time_value, name="time_value")
    if not 0.0 <= t_value <= contract.final_time:
        raise StageADevelopmentError("time_value is outside the experiment domain")
    coordinates = np.asarray(x, dtype=np.float64)
    if not np.all(np.isfinite(coordinates)):
        raise StageADevelopmentError("evaluation coordinates must be finite")
    if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}:
        position = scenario.discontinuity + contract.shock_speed(scenario) * t_value
        return np.where(
            coordinates <= position,
            scenario.left_density,
            scenario.right_density,
        ).astype(np.float64)
    if scenario.family != "RAREFACTION":
        raise StageADevelopmentError(f"unsupported Riemann family {scenario.family!r}")
    if t_value == 0.0:
        return np.where(
            coordinates <= scenario.discontinuity,
            scenario.left_density,
            scenario.right_density,
        ).astype(np.float64)
    left_front = scenario.discontinuity - contract.congestion_wave_speed * t_value
    right_front = scenario.discontinuity + contract.free_flow_speed * t_value
    return np.where(
        coordinates < left_front,
        scenario.left_density,
        np.where(
            coordinates <= right_front,
            contract.critical_density,
            scenario.right_density,
        ),
    ).astype(np.float64)


def exact_riemann_cell_averages(
    contract: SourceAdapterContract,
    scenario: AdapterScenario,
    cell_edges: Any,
    time_value: float,
) -> np.ndarray:
    """Return exact cell averages without point-sampling a discontinuity."""

    edges = np.asarray(cell_edges, dtype=np.float64)
    if edges.ndim != 1 or edges.size < 2 or not np.all(np.diff(edges) > 0.0):
        raise StageADevelopmentError("cell_edges must be a strictly increasing vector")
    t_value = _finite(time_value, name="time_value")
    if not 0.0 <= t_value <= contract.final_time:
        raise StageADevelopmentError("time_value is outside the experiment domain")
    if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"} or t_value == 0.0:
        boundary = (
            scenario.discontinuity + contract.shock_speed(scenario) * t_value
            if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}
            else scenario.discontinuity
        )
        breakpoints = (float(edges[0]), boundary, float(edges[-1]))
        states = (scenario.left_density, scenario.right_density)
    elif scenario.family == "RAREFACTION":
        breakpoints = (
            float(edges[0]),
            scenario.discontinuity - contract.congestion_wave_speed * t_value,
            scenario.discontinuity + contract.free_flow_speed * t_value,
            float(edges[-1]),
        )
        states = (
            scenario.left_density,
            contract.critical_density,
            scenario.right_density,
        )
    else:
        raise StageADevelopmentError(f"unsupported Riemann family {scenario.family!r}")
    widths = np.diff(edges)
    integrals = np.zeros_like(widths)
    for index, state in enumerate(states):
        segment_left = breakpoints[index]
        segment_right = breakpoints[index + 1]
        overlap = np.maximum(
            0.0,
            np.minimum(edges[1:], segment_right) - np.maximum(edges[:-1], segment_left),
        )
        integrals += float(state) * overlap
    return integrals / widths


def exact_domain_mass(
    contract: SourceAdapterContract,
    scenario: AdapterScenario,
    time_value: float,
) -> float:
    """Exact domain mass from the constant boundary traces."""

    t_value = _finite(time_value, name="time_value")
    initial = (
        scenario.discontinuity * scenario.left_density
        + (1.0 - scenario.discontinuity) * scenario.right_density
    )
    return float(
        initial
        + t_value
        * (
            contract.flux(scenario.left_density)
            - contract.flux(scenario.right_density)
        )
    )


def shock_position_from_samples(
    values: Any,
    coordinates: Any,
    *,
    left_density: float,
    right_density: float,
    minimum_resolved_jump_fraction: float,
) -> float | None:
    """Locate one resolved increasing midpoint crossing by linear interpolation."""

    samples = np.asarray(values, dtype=np.float64)
    positions = np.asarray(coordinates, dtype=np.float64)
    if samples.ndim != 1 or positions.shape != samples.shape or samples.size < 2:
        raise StageADevelopmentError("shock samples and coordinates are incompatible")
    if not np.all(np.isfinite(samples)) or not np.all(np.isfinite(positions)):
        raise StageADevelopmentError("shock samples and coordinates must be finite")
    if not np.all(np.diff(positions) > 0.0):
        raise StageADevelopmentError("shock coordinates must be strictly increasing")
    left = _finite(left_density, name="left_density")
    right = _finite(right_density, name="right_density")
    fraction = _finite(
        minimum_resolved_jump_fraction,
        name="minimum_resolved_jump_fraction",
        positive=True,
    )
    if right <= left or fraction > 1.0:
        raise StageADevelopmentError("shock states or jump fraction are inconsistent")
    midpoint = 0.5 * (left + right)
    required_half_span = 0.5 * fraction * (right - left)
    if (
        float(np.min(samples)) > midpoint - required_half_span
        or float(np.max(samples)) < midpoint + required_half_span
    ):
        return None
    above = samples >= midpoint
    if bool(above[0]) or not bool(above[-1]):
        return None
    crossings = np.flatnonzero((~above[:-1]) & above[1:])
    if crossings.size != 1:
        return None
    index = int(crossings[0])
    lower = float(samples[index])
    upper = float(samples[index + 1])
    if upper <= lower:
        return None
    weight = (midpoint - lower) / (upper - lower)
    return float(positions[index] + weight * (positions[index + 1] - positions[index]))


class _ForwardCounter:
    def __init__(self, torch_module: Any, jam_density: float) -> None:
        self.torch = torch_module
        self.jam_density = jam_density
        self.calls = 0
        self.points = 0
        self.minimum = math.inf
        self.maximum = -math.inf

    def hook(self, module: Any, inputs: Any, output: Any) -> None:
        del module, inputs
        if not self.torch.is_tensor(output):
            raise StageADevelopmentError("upstream model returned a non-tensor output")
        detached = output.detach()
        if detached.numel() == 0:
            raise StageADevelopmentError("neural forward output is empty")
        # The forward work is consumed even when the numerical checks below fail.
        self.calls += 1
        self.points += int(detached.numel())
        extrema = self.torch.stack((detached.amin(), detached.amax())).cpu().tolist()
        minimum, maximum = (float(extrema[0]), float(extrema[1]))
        if not (math.isfinite(minimum) and math.isfinite(maximum)):
            raise StageADevelopmentError("neural forward output is empty or non-finite")
        if minimum < -1e-7 or maximum > self.jam_density + 1e-7:
            raise StageADevelopmentError(
                f"density domain violated: [{minimum}, {maximum}]"
            )
        self.minimum = min(self.minimum, minimum)
        self.maximum = max(self.maximum, maximum)


def _finite_tensor(torch_module: Any, value: Any, *, name: str) -> float:
    if not torch_module.is_tensor(value) or not bool(torch_module.isfinite(value).all().item()):
        raise StageADevelopmentError(f"{name} is non-finite or not a tensor")
    result = float(value.detach().cpu().item())
    if not math.isfinite(result):
        raise StageADevelopmentError(f"{name} is non-finite")
    return result


def _finite_components(
    torch_module: Any,
    components: dict[str, Any],
    *,
    prefix: str,
) -> dict[str, float]:
    keys = list(components)
    values = [components[key] for key in keys]
    if any(
        not torch_module.is_tensor(value) or value.numel() != 1
        for value in values
    ):
        raise StageADevelopmentError(f"{prefix} contains a non-scalar tensor")
    numbers = torch_module.stack(
        [value.detach().reshape(()) for value in values]
    ).cpu().tolist()
    result = {key: float(value) for key, value in zip(keys, numbers)}
    if any(not math.isfinite(value) for value in result.values()):
        raise StageADevelopmentError(f"{prefix} contains a non-finite component")
    return result


def _record_points(
    counter: _ForwardCounter,
    before: int,
    category: str,
    execution: dict[str, int],
) -> int:
    observed = counter.points - before
    execution[category] += observed
    return observed


def _consume_points(
    counter: _ForwardCounter,
    before: int,
    expected: int,
    category: str,
    execution: dict[str, int],
) -> int:
    observed = _record_points(counter, before, category, execution)
    if observed != expected:
        raise StageADevelopmentError(
            f"{category} used {observed} network points, expected exactly {expected}"
        )
    return observed


def _invoke_and_count_success(
    action: Callable[[], Any],
    execution: dict[str, int],
    category: str,
) -> None:
    """Count a state-changing call only after it returns successfully."""

    action()
    execution[category] += 1


def _optimizer_step(
    *,
    torch_module: Any,
    model: Any,
    loss: Any,
    optimizer: Any,
    scheduler: Any,
    clip_norm: float,
    execution: dict[str, int],
) -> float:
    _finite_tensor(torch_module, loss, name="aggregate training loss")
    loss.backward()
    parameters = [parameter for parameter in model.parameters() if parameter.requires_grad]
    if not parameters or any(parameter.grad is None for parameter in parameters):
        raise StageADevelopmentError("a trainable parameter has no gradient")
    gradients = torch_module.cat(
        [parameter.grad.detach().reshape(-1) for parameter in parameters]
    )
    if not bool(torch_module.isfinite(gradients).all().item()):
        raise StageADevelopmentError("a trainable parameter has a non-finite gradient")
    reported = torch_module.nn.utils.clip_grad_norm_(parameters, max_norm=clip_norm)
    clipped_norm = _finite_tensor(torch_module, reported, name="gradient norm before clipping")
    _invoke_and_count_success(optimizer.step, execution, "optimizer_steps")
    # The optimizer update remains counted if the subsequent scheduler or
    # parameter check rejects the numerical result.
    _invoke_and_count_success(scheduler.step, execution, "scheduler_steps")
    parameter_values = torch_module.cat(
        [parameter.detach().reshape(-1) for parameter in parameters]
    )
    if not bool(torch_module.isfinite(parameter_values).all().item()):
        raise StageADevelopmentError("optimizer produced a non-finite parameter")
    return clipped_norm


def _start_timing(torch_module: Any, device: Any) -> tuple[float, Any | None, Any | None]:
    start_event = end_event = None
    if device.type == "cuda":
        torch_module.cuda.synchronize(device)
        start_event = torch_module.cuda.Event(enable_timing=True)
        end_event = torch_module.cuda.Event(enable_timing=True)
        start_event.record(torch_module.cuda.current_stream(device))
    return time.perf_counter(), start_event, end_event


def _finish_timing(
    torch_module: Any,
    device: Any,
    started: float,
    start_event: Any | None,
    end_event: Any | None,
) -> dict[str, Any]:
    gpu_seconds: float | None = None
    if device.type == "cuda" and start_event is not None and end_event is not None:
        end_event.record(torch_module.cuda.current_stream(device))
        torch_module.cuda.synchronize(device)
        gpu_seconds = float(start_event.elapsed_time(end_event) / 1000.0)
    return {
        "scope": "INITIAL_VALIDATION_TRAINING_PERIODIC_VALIDATION_AND_METRIC_EVALUATION",
        "wall_seconds": float(time.perf_counter() - started),
        "gpu_seconds": gpu_seconds,
    }


def _trapezoid(values: np.ndarray, coordinates: np.ndarray) -> float:
    return float(np.sum(0.5 * (values[:-1] + values[1:]) * np.diff(coordinates)))


def _build_analytic_reference(
    experiment: StageAExperiment,
    scenario: AdapterScenario,
) -> dict[float, dict[str, Any]]:
    domain = experiment.source_contract.document["problem"]["domain"]
    x_values = np.linspace(
        float(domain["x_min"]),
        float(domain["x_max"]),
        experiment.evaluation_grid_size,
        dtype=np.float64,
    )
    reference: dict[float, dict[str, Any]] = {}
    for time_value in experiment.snapshot_times:
        truth = triangular_lwr_riemann_state(
            experiment.source_contract,
            scenario,
            x_values,
            time_value,
        )
        reference[time_value] = {
            "x": x_values,
            "density": truth,
            "mass": exact_domain_mass(experiment.source_contract, scenario, time_value),
            "shock_position": (
                scenario.discontinuity
                + experiment.source_contract.shock_speed(scenario) * time_value
                if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}
                else None
            ),
        }
    return reference


def _evaluate_neural_metrics(
    *,
    model: Any,
    problem: HomogeneousTriangularLWRProblem,
    scenario: AdapterScenario,
    experiment: StageAExperiment,
    analytic: dict[float, dict[str, Any]],
    torch_module: Any,
    device: Any,
    counter: _ForwardCounter,
    execution: dict[str, int],
) -> dict[str, Any]:
    was_training = bool(model.training)
    model.eval()
    per_snapshot: list[dict[str, Any]] = []
    before = counter.points
    try:
        for time_value in experiment.snapshot_times:
            item = analytic[time_value]
            x_values = item["x"]
            x_tensor = torch_module.tensor(
                x_values,
                dtype=torch_module.float32,
                device=device,
            ).view(-1, 1)
            t_tensor = torch_module.full_like(x_tensor, float(time_value))
            with torch_module.no_grad():
                prediction = (
                    model(x_tensor, t_tensor).detach().cpu().numpy().reshape(-1).astype(np.float64)
                )
            truth = item["density"]
            absolute_error = np.abs(prediction - truth)
            absolute_l1 = _trapezoid(absolute_error, x_values)
            denominator = _trapezoid(np.abs(truth), x_values)
            predicted_mass = _trapezoid(prediction, x_values)
            exact_shock = item["shock_position"]
            observed_shock = None
            shock_error = None
            if exact_shock is not None:
                observed_shock = shock_position_from_samples(
                    prediction,
                    x_values,
                    left_density=scenario.left_density,
                    right_density=scenario.right_density,
                    minimum_resolved_jump_fraction=experiment.shock_jump_fraction,
                )
                if observed_shock is not None:
                    shock_error = abs(observed_shock - float(exact_shock))
            per_snapshot.append(
                {
                    "time": float(time_value),
                    "absolute_l1_error": absolute_l1,
                    "relative_l1_error": absolute_l1 / (denominator + experiment.l1_floor),
                    "predicted_domain_mass": predicted_mass,
                    "exact_domain_mass": float(item["mass"]),
                    "absolute_domain_mass_error": abs(predicted_mass - float(item["mass"])),
                    "exact_shock_position": exact_shock,
                    "observed_shock_position": observed_shock,
                    "shock_localization_absolute_error": shock_error,
                    "density_minimum": float(np.min(prediction)),
                    "density_maximum": float(np.max(prediction)),
                }
            )
    except Exception:
        _record_points(
            counter,
            before,
            "metric_network_point_evaluations",
            execution,
        )
        raise
    else:
        _consume_points(
            counter,
            before,
            METRIC_POINTS_PER_METHOD_SCENARIO,
            "metric_network_point_evaluations",
            execution,
        )
    finally:
        model.train(was_training)
    shock_errors = [
        row["shock_localization_absolute_error"]
        for row in per_snapshot
        if row["shock_localization_absolute_error"] is not None
    ]
    return {
        "mean_relative_l1_error": float(np.mean([row["relative_l1_error"] for row in per_snapshot])),
        "mean_absolute_l1_error": float(np.mean([row["absolute_l1_error"] for row in per_snapshot])),
        "mean_absolute_domain_mass_error": float(
            np.mean([row["absolute_domain_mass_error"] for row in per_snapshot])
        ),
        "shock_localization_available_snapshots": len(shock_errors),
        "mean_shock_localization_absolute_error": (
            float(np.mean(shock_errors)) if shock_errors else None
        ),
        "per_snapshot": per_snapshot,
    }


class _CountingFVMProblem:
    def __init__(
        self,
        problem: HomogeneousTriangularLWRProblem,
    ) -> None:
        self.problem = problem
        self.data = problem.data
        self.time_steps = 0

    @property
    def equation(self) -> str:
        # The pinned upstream FVM reads this attribute after every update.
        return self.problem.equation

    def u0_np(self, x: Any) -> Any:
        return self.problem.u0_np(x)

    def godunov_flux_np(self, left: Any, right: Any) -> Any:
        flux = self.problem.godunov_flux_np(left, right)
        # Once the numerical flux has been evaluated, the work for one complete
        # cell-update vector has been consumed and the upstream update is next.
        # Retain that attempted step locally so the caller's finally block can
        # preserve it even when the upstream solver subsequently fails.
        self.time_steps += 1
        return flux

    def max_speed_np(self, density: Any) -> float:
        return self.problem.max_speed_np(density)


def _run_finite_volume_reference(
    *,
    problem: HomogeneousTriangularLWRProblem,
    scenario: AdapterScenario,
    experiment: StageAExperiment,
    bindings: ExtendedUpstreamBindings,
    execution: dict[str, int],
) -> dict[str, Any]:
    source_profile = experiment.source_contract.document["preserved_upstream_profile"]
    fv_config = source_profile["finite_volume_reference"]
    cell_count = int(fv_config["space_cells"])
    cfl = float(fv_config["cfl"])
    positive_times = [value for value in experiment.snapshot_times if value > 0.0]
    snapshots: dict[float, Any] = {}
    centers: np.ndarray | None = None
    call_records: list[dict[str, Any]] = []
    started = time.perf_counter()
    for target_time in positive_times:
        proxy = _CountingFVMProblem(problem)
        execution["finite_volume_solver_calls"] += 1
        try:
            observed_centers, observed_snapshots = bindings.run_fvm(
                proxy,
                [0.0, float(target_time)],
                cell_count,
                cfl,
            )
        finally:
            execution["finite_volume_time_steps"] += proxy.time_steps
            execution["finite_volume_cell_updates"] += proxy.time_steps * cell_count
        observed_centers = np.asarray(observed_centers, dtype=np.float64)
        if centers is None:
            centers = observed_centers
            snapshots[0.0] = observed_snapshots[0.0]
        elif not np.array_equal(centers, observed_centers):
            raise StageADevelopmentError("finite-volume cell centers changed across target-time runs")
        if target_time not in observed_snapshots:
            raise StageADevelopmentError(
                f"finite-volume target snapshot {target_time} is missing"
            )
        snapshots[target_time] = observed_snapshots[target_time]
        call_records.append(
            {
                "target_time": float(target_time),
                "time_steps": proxy.time_steps,
                "cell_updates": proxy.time_steps * cell_count,
            }
        )
    wall_seconds = time.perf_counter() - started
    if centers is None:
        raise StageADevelopmentError("finite-volume design has no positive target time")
    dx = 1.0 / cell_count
    edges = np.linspace(0.0, 1.0, cell_count + 1, dtype=np.float64)
    per_snapshot: list[dict[str, Any]] = []
    for time_value in experiment.snapshot_times:
        values = np.asarray(snapshots[time_value], dtype=np.float64)
        if values.shape != (cell_count,) or not np.all(np.isfinite(values)):
            raise StageADevelopmentError("finite-volume snapshot is missing or non-finite")
        if float(np.min(values)) < -1e-10 or float(np.max(values)) > experiment.source_contract.jam_density + 1e-10:
            raise StageADevelopmentError("finite-volume reference left the density domain")
        exact_averages = exact_riemann_cell_averages(
            experiment.source_contract,
            scenario,
            edges,
            time_value,
        )
        absolute_l1 = float(dx * np.sum(np.abs(values - exact_averages)))
        denominator = float(dx * np.sum(np.abs(exact_averages)))
        predicted_mass = float(dx * np.sum(values))
        exact_mass = exact_domain_mass(experiment.source_contract, scenario, time_value)
        exact_shock = None
        observed_shock = None
        shock_error = None
        if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}:
            exact_shock = (
                scenario.discontinuity
                + experiment.source_contract.shock_speed(scenario) * time_value
            )
            observed_shock = shock_position_from_samples(
                values,
                centers,
                left_density=scenario.left_density,
                right_density=scenario.right_density,
                minimum_resolved_jump_fraction=experiment.shock_jump_fraction,
            )
            if observed_shock is not None:
                shock_error = abs(observed_shock - exact_shock)
        per_snapshot.append(
            {
                "time": float(time_value),
                "absolute_l1_error": absolute_l1,
                "relative_l1_error": absolute_l1 / (denominator + experiment.l1_floor),
                "predicted_domain_mass": predicted_mass,
                "exact_domain_mass": exact_mass,
                "absolute_domain_mass_error": abs(predicted_mass - exact_mass),
                "exact_shock_position": exact_shock,
                "observed_shock_position": observed_shock,
                "shock_localization_absolute_error": shock_error,
            }
        )
    realized_steps = sum(record["time_steps"] for record in call_records)
    scenario_count = len(experiment.source_contract.scenarios)
    maximum_steps = int(
        experiment.document["budget"]["finite_volume_time_step_ceiling"]
    ) // scenario_count
    if realized_steps > maximum_steps:
        raise StageADevelopmentError(
            f"finite-volume reference used {realized_steps} steps above ceiling {maximum_steps}"
        )
    shock_errors = [
        row["shock_localization_absolute_error"]
        for row in per_snapshot
        if row["shock_localization_absolute_error"] is not None
    ]
    return {
        "space_cells": cell_count,
        "cfl": cfl,
        "snapshot_alignment": "SEPARATE_UPSTREAM_RUN_PER_POSITIVE_SNAPSHOT_AS_FINAL_TIME",
        "solver_calls": len(call_records),
        "target_time_runs": call_records,
        "time_steps": realized_steps,
        "cell_updates": realized_steps * cell_count,
        "wall_seconds": wall_seconds,
        "mean_relative_l1_error": float(np.mean([row["relative_l1_error"] for row in per_snapshot])),
        "mean_absolute_domain_mass_error": float(
            np.mean([row["absolute_domain_mass_error"] for row in per_snapshot])
        ),
        "shock_localization_available_snapshots": len(shock_errors),
        "mean_shock_localization_absolute_error": (
            float(np.mean(shock_errors)) if shock_errors else None
        ),
        "per_snapshot": per_snapshot,
    }


def _common_inputs(
    *,
    problem: HomogeneousTriangularLWRProblem,
    experiment: StageAExperiment,
    bindings: ExtendedUpstreamBindings,
    torch_module: Any,
    device: Any,
) -> dict[str, Any]:
    profile = experiment.source_contract.document["preserved_upstream_profile"]
    volumes = profile["control_volumes"]
    sampling = profile["sampling_and_validation"]
    q = int(volumes["gauss_legendre_face_order"])
    nodes_gl, weights_gl = bindings.base.gauss_legendre(q, device)
    n_bc = int(sampling["boundary_interval_count"])
    bc_left, bc_right = bindings.base.prepare_bc_points(problem, n_bc, device)
    return {
        "q": q,
        "nodes_gl": nodes_gl,
        "weights_gl": weights_gl,
        "bc_left": bc_left,
        "bc_right": bc_right,
        "ht_bc": (problem.data.tfinal - problem.data.t0) / (2.0 * n_bc),
        "k_vals": torch_module.linspace(
            problem.data.k_lo,
            problem.data.k_hi,
            problem.data.n_k,
            dtype=torch_module.float32,
            device=device,
        ),
        "we_grid": bindings.base.prepare_random_grid(
            problem,
            int(volumes["space_count"]) * int(volumes["time_count"]),
            nodes_gl,
            q,
            device,
        ),
        "we_validation_grid": bindings.prepare_structured_grid(
            problem,
            int(volumes["space_count"]),
            int(volumes["time_count"]),
            nodes_gl,
            q,
            device,
        ),
        "we_ic_x": torch_module.linspace(
            problem.data.a,
            problem.data.b,
            int(sampling["we_soft_initial_points"]),
            dtype=torch_module.float32,
            device=device,
        ).view(-1, 1),
        "dt_mesh": (problem.data.tfinal - problem.data.t0) / int(volumes["time_count"]),
    }


def _validation_update(
    stopper: Any,
    model: Any,
    value: float,
    diagnostics: dict[str, float],
    step: int,
    best: dict[str, Any],
) -> bool:
    previous_best = float(stopper.best)
    should_stop = bool(stopper.step(model, value))
    if float(stopper.best) != previous_best:
        best.clear()
        best.update(
            {
                "step": step,
                "loss": float(stopper.best),
                "diagnostics": diagnostics,
            }
        )
    return should_stop


def _train_we(
    *,
    problem: HomogeneousTriangularLWRProblem,
    scenario: AdapterScenario,
    experiment: StageAExperiment,
    bindings: ExtendedUpstreamBindings,
    common: dict[str, Any],
    analytic: dict[float, dict[str, Any]],
    torch_module: Any,
    device: Any,
    execution: dict[str, int],
    log_handle: Any,
) -> dict[str, Any]:
    profile = experiment.source_contract.document["preserved_upstream_profile"]
    network = profile["network"]
    optimization = profile["optimization"]
    steps = int(optimization["adam_steps"])
    interval = int(optimization["validation_every_steps"])
    model = bindings.base.WEPINN(
        problem,
        dt=common["dt_mesh"],
        n_experts=int(network["experts"]),
        n_hidden=int(network["hidden_layers"]),
        hidden_dim=int(network["hidden_width"]),
        hard_ic=bool(network["we_hard_initial_condition"]),
        activation_name="tanh",
    ).to(device)
    normalizer = bindings.base.RunningNormalizer(
        ["cons", "ent", "ic"],
        float(optimization["running_normalizer_momentum"]),
    )
    al_state = bindings.base.DualAugmentedLagrangianState(
        update_freq=int(optimization["dual_update_frequency"])
    )
    optimizer = torch_module.optim.Adam(
        model.parameters(), lr=float(optimization["learning_rate"])
    )
    scheduler = torch_module.optim.lr_scheduler.CosineAnnealingLR(
        optimizer,
        T_max=steps,
        eta_min=float(optimization["cosine_eta_min"]),
    )
    counter = _ForwardCounter(torch_module, experiment.source_contract.jam_density)
    hook = model.register_forward_hook(counter.hook)

    def aux_state() -> dict[str, Any]:
        return {
            "normalizer": normalizer.state_dict(),
            "al": copy.deepcopy(vars(al_state)),
            "temperature": model.temp,
        }

    def load_aux_state(state: dict[str, Any]) -> None:
        normalizer.load_state_dict(state["normalizer"])
        for key, value in state["al"].items():
            setattr(al_state, key, copy.deepcopy(value))
        model.set_temperature(state["temperature"])

    stopper = bindings.EarlyStopper(
        int(optimization["early_stopping_patience"]),
        extra_state_getter=aux_state,
        extra_state_loader=load_aux_state,
    )

    def validate() -> tuple[float, dict[str, float]]:
        before = counter.points
        execution["validation_calls"] += 1
        try:
            losses = bindings.base.compute_we_losses(
                model,
                problem,
                common["we_validation_grid"],
                common["k_vals"],
                common["weights_gl"],
                common["q"],
                common["bc_left"],
                common["bc_right"],
                common["ht_bc"],
                common["we_ic_x"],
                True,
                common["nodes_gl"],
                device,
            )
        except Exception:
            _record_points(
                counter,
                before,
                "validation_network_point_evaluations",
                execution,
            )
            raise
        _consume_points(
            counter,
            before,
            WE_POINTS_PER_LOSS_CALL,
            "validation_network_point_evaluations",
            execution,
        )
        diagnostics = _finite_components(
            torch_module,
            dict(zip(("conservation", "entropy", "boundary", "initial"), losses)),
            prefix="WE validation",
        )
        return float(sum(diagnostics.values())), diagnostics

    started, gpu_start, gpu_end = _start_timing(torch_module, device)
    best: dict[str, Any] = {}
    last_components: dict[str, float] | None = None
    last_gradient_norm: float | None = None
    realized_steps = 0
    validation_calls = 0
    stopping_reason = "OPTIMIZER_STEP_LIMIT_REACHED"
    try:
        initial_value, initial_diagnostics = validate()
        validation_calls += 1
        _validation_update(stopper, model, initial_value, initial_diagnostics, 0, best)
        for epoch in range(steps):
            realized_steps = epoch + 1
            fraction = min(epoch / max(steps // 2, 1), 1.0)
            model.set_temperature(
                model.temp_init + fraction * (model.temp_final - model.temp_init)
            )
            optimizer.zero_grad()
            before = counter.points
            try:
                loss_cons, loss_ent, loss_bc, loss_ic = bindings.base.compute_we_losses(
                    model,
                    problem,
                    common["we_grid"],
                    common["k_vals"],
                    common["weights_gl"],
                    common["q"],
                    common["bc_left"],
                    common["bc_right"],
                    common["ht_bc"],
                    common["we_ic_x"],
                    True,
                    common["nodes_gl"],
                    device,
                )
            except Exception:
                _record_points(
                    counter,
                    before,
                    "training_network_point_evaluations",
                    execution,
                )
                raise
            _consume_points(
                counter,
                before,
                WE_POINTS_PER_LOSS_CALL,
                "training_network_point_evaluations",
                execution,
            )
            last_components = _finite_components(
                torch_module,
                {
                    "conservation": loss_cons,
                    "entropy": loss_ent,
                    "boundary": loss_bc,
                    "initial": loss_ic,
                },
                prefix="WE training",
            )
            normalized = normalizer.normalize(
                {"cons": loss_cons, "ent": loss_ent, "ic": loss_ic}
            )
            aggregate = al_state.compute_loss(
                normalized["cons"],
                normalized["ent"],
                normalized["ic"],
                loss_bc,
            )
            last_gradient_norm = _optimizer_step(
                torch_module=torch_module,
                model=model,
                loss=aggregate,
                optimizer=optimizer,
                scheduler=scheduler,
                clip_norm=float(optimization["gradient_clip_norm"]),
                execution=execution,
            )
            if realized_steps % al_state.update_freq == 0:
                al_state.dual_update(
                    last_components["conservation"],
                    last_components["entropy"],
                    last_components["initial"],
                )
            if realized_steps % interval == 0:
                value, diagnostics = validate()
                validation_calls += 1
                _log(
                    log_handle,
                    "NEURAL_METHOD_PROGRESS",
                    scenario_id=scenario.scenario_id,
                    method_id=WE_METHOD,
                    optimizer_steps=realized_steps,
                    validation_loss=value,
                )
                if _validation_update(
                    stopper, model, value, diagnostics, realized_steps, best
                ):
                    stopping_reason = "EARLY_STOPPING_PATIENCE_EXHAUSTED"
                    break
        stopper.restore(model)
        model.set_temperature(model.temp_final)
        metrics = _evaluate_neural_metrics(
            model=model,
            problem=problem,
            scenario=scenario,
            experiment=experiment,
            analytic=analytic,
            torch_module=torch_module,
            device=device,
            counter=counter,
            execution=execution,
        )
    finally:
        timing = _finish_timing(
            torch_module, device, started, gpu_start, gpu_end
        )
        hook.remove()
    if not best or last_components is None or last_gradient_norm is None:
        raise StageADevelopmentError("WE-PINN did not complete its fixed initialization and update path")
    expected_points = (
        realized_steps * WE_POINTS_PER_LOSS_CALL
        + validation_calls * WE_POINTS_PER_LOSS_CALL
        + METRIC_POINTS_PER_METHOD_SCENARIO
    )
    if counter.points != expected_points:
        raise StageADevelopmentError("WE-PINN realized point accounting drifted")
    return {
        "method_id": WE_METHOD,
        "optimizer_step_ceiling": steps,
        "realized_optimizer_steps": realized_steps,
        "scheduler_steps": realized_steps,
        "validation_calls": validation_calls,
        "best_validation_step": best["step"],
        "best_validation_loss": best["loss"],
        "best_validation_diagnostics": best["diagnostics"],
        "last_training_components": last_components,
        "last_gradient_norm_before_clip": last_gradient_norm,
        "stopping_reason": stopping_reason,
        "training_network_point_evaluations": realized_steps * WE_POINTS_PER_LOSS_CALL,
        "validation_network_point_evaluations": validation_calls * WE_POINTS_PER_LOSS_CALL,
        "metric_network_point_evaluations": METRIC_POINTS_PER_METHOD_SCENARIO,
        "total_network_point_evaluations": counter.points,
        "density_minimum_over_all_forwards": counter.minimum,
        "density_maximum_over_all_forwards": counter.maximum,
        "timing": timing,
        "metrics": metrics,
    }


def _train_standard(
    *,
    problem: HomogeneousTriangularLWRProblem,
    scenario: AdapterScenario,
    experiment: StageAExperiment,
    bindings: ExtendedUpstreamBindings,
    common: dict[str, Any],
    analytic: dict[float, dict[str, Any]],
    torch_module: Any,
    device: Any,
    execution: dict[str, int],
    log_handle: Any,
) -> dict[str, Any]:
    profile = experiment.source_contract.document["preserved_upstream_profile"]
    network = profile["network"]
    sampling = profile["sampling_and_validation"]
    optimization = profile["optimization"]
    steps = int(optimization["adam_steps"])
    interval = int(optimization["validation_every_steps"])
    n_interior = int(sampling["standard_interior_points_per_step"])
    n_initial = int(sampling["standard_initial_points_per_step"])
    model = bindings.base.StandardPINN(
        problem,
        n_hidden=int(network["hidden_layers"]),
        hidden_dim=int(network["hidden_width"]),
        activation_name="tanh",
    ).to(device)
    optimizer = torch_module.optim.Adam(
        model.parameters(), lr=float(optimization["learning_rate"])
    )
    scheduler = torch_module.optim.lr_scheduler.CosineAnnealingLR(
        optimizer,
        T_max=steps,
        eta_min=float(optimization["cosine_eta_min"]),
    )
    validation_x, validation_t = bindings.sample_interior(problem, n_interior, device)
    validation_ic_x, validation_ic_t = bindings.sample_ic(problem, n_initial, device)
    counter = _ForwardCounter(torch_module, experiment.source_contract.jam_density)
    hook = model.register_forward_hook(counter.hook)
    stopper = bindings.EarlyStopper(int(optimization["early_stopping_patience"]))

    def validate() -> tuple[float, dict[str, float]]:
        before = counter.points
        execution["validation_calls"] += 1
        try:
            pde = torch_module.mean(
                bindings.pde_residual(
                    model, problem, validation_x, validation_t
                )
                ** 2
            )
            initial = torch_module.mean(
                (
                    model(validation_ic_x, validation_ic_t)
                    - problem.u0_torch(validation_ic_x)
                )
                ** 2
            )
            boundary = bindings.compute_bc_loss(
                model,
                problem,
                common["bc_left"],
                common["bc_right"],
                common["ht_bc"],
                common["nodes_gl"],
                common["weights_gl"],
                common["q"],
                device,
            )
        except Exception:
            _record_points(
                counter,
                before,
                "validation_network_point_evaluations",
                execution,
            )
            raise
        _consume_points(
            counter,
            before,
            STANDARD_POINTS_PER_LOSS_CALL,
            "validation_network_point_evaluations",
            execution,
        )
        diagnostics = _finite_components(
            torch_module,
            {"pde": pde, "initial": initial, "boundary": boundary},
            prefix="standard-PINN validation",
        )
        return float(sum(diagnostics.values())), diagnostics

    started, gpu_start, gpu_end = _start_timing(torch_module, device)
    best: dict[str, Any] = {}
    last_components: dict[str, float] | None = None
    last_gradient_norm: float | None = None
    realized_steps = 0
    validation_calls = 0
    stopping_reason = "OPTIMIZER_STEP_LIMIT_REACHED"
    try:
        initial_value, initial_diagnostics = validate()
        validation_calls += 1
        _validation_update(stopper, model, initial_value, initial_diagnostics, 0, best)
        for epoch in range(steps):
            realized_steps = epoch + 1
            optimizer.zero_grad()
            before = counter.points
            try:
                loss_pde, loss_ic, loss_bc = bindings.base.compute_pinn_losses(
                    model,
                    problem,
                    n_interior,
                    n_initial,
                    common["bc_left"],
                    common["bc_right"],
                    common["ht_bc"],
                    common["nodes_gl"],
                    common["weights_gl"],
                    common["q"],
                    device,
                )
            except Exception:
                _record_points(
                    counter,
                    before,
                    "training_network_point_evaluations",
                    execution,
                )
                raise
            _consume_points(
                counter,
                before,
                STANDARD_POINTS_PER_LOSS_CALL,
                "training_network_point_evaluations",
                execution,
            )
            last_components = _finite_components(
                torch_module,
                {"pde": loss_pde, "initial": loss_ic, "boundary": loss_bc},
                prefix="standard-PINN training",
            )
            aggregate = loss_pde + loss_ic + loss_bc
            last_gradient_norm = _optimizer_step(
                torch_module=torch_module,
                model=model,
                loss=aggregate,
                optimizer=optimizer,
                scheduler=scheduler,
                clip_norm=float(optimization["gradient_clip_norm"]),
                execution=execution,
            )
            if realized_steps % interval == 0:
                value, diagnostics = validate()
                validation_calls += 1
                _log(
                    log_handle,
                    "NEURAL_METHOD_PROGRESS",
                    scenario_id=scenario.scenario_id,
                    method_id=STANDARD_METHOD,
                    optimizer_steps=realized_steps,
                    validation_loss=value,
                )
                if _validation_update(
                    stopper, model, value, diagnostics, realized_steps, best
                ):
                    stopping_reason = "EARLY_STOPPING_PATIENCE_EXHAUSTED"
                    break
        stopper.restore(model)
        metrics = _evaluate_neural_metrics(
            model=model,
            problem=problem,
            scenario=scenario,
            experiment=experiment,
            analytic=analytic,
            torch_module=torch_module,
            device=device,
            counter=counter,
            execution=execution,
        )
    finally:
        timing = _finish_timing(
            torch_module, device, started, gpu_start, gpu_end
        )
        hook.remove()
    if not best or last_components is None or last_gradient_norm is None:
        raise StageADevelopmentError("standard PINN did not complete its fixed initialization and update path")
    expected_points = (
        realized_steps * STANDARD_POINTS_PER_LOSS_CALL
        + validation_calls * STANDARD_POINTS_PER_LOSS_CALL
        + METRIC_POINTS_PER_METHOD_SCENARIO
    )
    if counter.points != expected_points:
        raise StageADevelopmentError("standard-PINN realized point accounting drifted")
    return {
        "method_id": STANDARD_METHOD,
        "optimizer_step_ceiling": steps,
        "realized_optimizer_steps": realized_steps,
        "scheduler_steps": realized_steps,
        "validation_calls": validation_calls,
        "best_validation_step": best["step"],
        "best_validation_loss": best["loss"],
        "best_validation_diagnostics": best["diagnostics"],
        "last_training_components": last_components,
        "last_gradient_norm_before_clip": last_gradient_norm,
        "stopping_reason": stopping_reason,
        "training_network_point_evaluations": realized_steps * STANDARD_POINTS_PER_LOSS_CALL,
        "validation_network_point_evaluations": validation_calls * STANDARD_POINTS_PER_LOSS_CALL,
        "metric_network_point_evaluations": METRIC_POINTS_PER_METHOD_SCENARIO,
        "total_network_point_evaluations": counter.points,
        "density_minimum_over_all_forwards": counter.minimum,
        "density_maximum_over_all_forwards": counter.maximum,
        "timing": timing,
        "metrics": metrics,
    }


def _aggregate_method_metrics(
    scenarios: list[dict[str, Any]],
) -> dict[str, Any]:
    aggregate: dict[str, Any] = {}
    for method_id in METHOD_ORDER:
        rows = [scenario["methods"][method_id] for scenario in scenarios]
        aggregate[method_id] = {
            "completed_scenarios": len(rows),
            "realized_optimizer_steps": sum(row["realized_optimizer_steps"] for row in rows),
            "network_point_evaluations": sum(row["total_network_point_evaluations"] for row in rows),
            "wall_seconds": float(sum(row["timing"]["wall_seconds"] for row in rows)),
            "gpu_seconds": (
                float(sum(row["timing"]["gpu_seconds"] for row in rows))
                if rows and all(row["timing"]["gpu_seconds"] is not None for row in rows)
                else None
            ),
            "mean_of_scenario_mean_relative_l1_error": float(
                np.mean([row["metrics"]["mean_relative_l1_error"] for row in rows])
            ),
            "mean_of_scenario_mean_absolute_domain_mass_error": float(
                np.mean([row["metrics"]["mean_absolute_domain_mass_error"] for row in rows])
            ),
        }
    return aggregate


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(
        json.dumps(
            {"time_utc": _utc_now(), "event": event, **fields},
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
        )
        + "\n"
    )
    handle.flush()


def _write_json_exclusive(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(
            value,
            handle,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")


def run_stage_a_development(
    *,
    experiment_config_path: str | Path,
    source_contract_path: str | Path,
    preflight_summary_path: str | Path,
    output_dir: str | Path,
    upstream_root: str | Path,
    device_text: str,
) -> dict[str, Any]:
    """Run the fixed six-scenario development experiment on one server device."""

    source_contract = load_source_adapter_contract(source_contract_path)
    experiment = load_stage_a_experiment(experiment_config_path, source_contract)
    preflight = validate_source_parity_preflight(preflight_summary_path, experiment)
    checkout = inspect_upstream_checkout(upstream_root, source_contract)
    try:
        base_bindings = import_upstream_bindings(checkout.root)
        bindings = import_extended_upstream_bindings(checkout.root, base_bindings)
    except SourceParityPreflightError as error:
        raise StageADevelopmentError(str(error)) from error

    # Deliberately deferred: the runner has already enforced Linux + explicit ack.
    import torch

    device = _configure_torch(torch, device_text)
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=False)
    log_path = destination / "run.log"
    summary_path = destination / "run-summary.json"
    execution = {
        "optimizer_steps": 0,
        "scheduler_steps": 0,
        "training_network_point_evaluations": 0,
        "validation_network_point_evaluations": 0,
        "metric_network_point_evaluations": 0,
        "validation_calls": 0,
        "finite_volume_solver_calls": 0,
        "finite_volume_time_steps": 0,
        "finite_volume_cell_updates": 0,
        "analytic_truth_point_evaluations": 0,
        "lbfgs_steps": 0,
    }
    scenario_results: list[dict[str, Any]] = []
    failure: Exception | None = None
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(
            log_handle,
            "STAGE_A_DEVELOPMENT_STARTED",
            device=str(device),
            upstream_head=checkout.head,
            scenario_count=len(source_contract.scenarios),
        )
        try:
            for scenario in source_contract.scenarios:
                np.random.seed(scenario.seed)
                torch.manual_seed(scenario.seed)
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(scenario.seed)
                problem = HomogeneousTriangularLWRProblem(
                    source_contract,
                    scenario,
                    torch_module=torch,
                    numpy_module=np,
                )
                common = _common_inputs(
                    problem=problem,
                    experiment=experiment,
                    bindings=bindings,
                    torch_module=torch,
                    device=device,
                )
                analytic = _build_analytic_reference(experiment, scenario)
                execution["analytic_truth_point_evaluations"] += (
                    len(experiment.snapshot_times) * experiment.evaluation_grid_size
                )
                fv_result = _run_finite_volume_reference(
                    problem=problem,
                    scenario=scenario,
                    experiment=experiment,
                    bindings=bindings,
                    execution=execution,
                )
                methods: dict[str, Any] = {}
                methods[WE_METHOD] = _train_we(
                    problem=problem,
                    scenario=scenario,
                    experiment=experiment,
                    bindings=bindings,
                    common=common,
                    analytic=analytic,
                    torch_module=torch,
                    device=device,
                    execution=execution,
                    log_handle=log_handle,
                )
                _log(
                    log_handle,
                    "NEURAL_METHOD_COMPLETED",
                    scenario_id=scenario.scenario_id,
                    method_id=WE_METHOD,
                    realized_optimizer_steps=methods[WE_METHOD]["realized_optimizer_steps"],
                    network_point_evaluations=methods[WE_METHOD]["total_network_point_evaluations"],
                    stopping_reason=methods[WE_METHOD]["stopping_reason"],
                )
                methods[STANDARD_METHOD] = _train_standard(
                    problem=problem,
                    scenario=scenario,
                    experiment=experiment,
                    bindings=bindings,
                    common=common,
                    analytic=analytic,
                    torch_module=torch,
                    device=device,
                    execution=execution,
                    log_handle=log_handle,
                )
                _log(
                    log_handle,
                    "NEURAL_METHOD_COMPLETED",
                    scenario_id=scenario.scenario_id,
                    method_id=STANDARD_METHOD,
                    realized_optimizer_steps=methods[STANDARD_METHOD]["realized_optimizer_steps"],
                    network_point_evaluations=methods[STANDARD_METHOD]["total_network_point_evaluations"],
                    stopping_reason=methods[STANDARD_METHOD]["stopping_reason"],
                )
                scenario_result = {
                    "scenario_id": scenario.scenario_id,
                    "family": scenario.family,
                    "seed": scenario.seed,
                    "left_density": scenario.left_density,
                    "right_density": scenario.right_density,
                    "discontinuity": scenario.discontinuity,
                    "shock_speed": (
                        source_contract.shock_speed(scenario)
                        if scenario.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}
                        else None
                    ),
                    "finite_volume_reference": fv_result,
                    "methods": methods,
                }
                scenario_results.append(scenario_result)
                _log(
                    log_handle,
                    "SCENARIO_COMPLETED",
                    scenario_id=scenario.scenario_id,
                    family=scenario.family,
                )
            if execution["optimizer_steps"] > int(
                experiment.document["budget"]["development_optimizer_step_ceiling"]
            ):
                raise StageADevelopmentError("development optimizer-step ceiling exceeded")
            if execution["scheduler_steps"] != execution["optimizer_steps"]:
                raise StageADevelopmentError("optimizer and cosine-scheduler step counts differ")
            total_neural_points = (
                execution["training_network_point_evaluations"]
                + execution["validation_network_point_evaluations"]
                + execution["metric_network_point_evaluations"]
            )
            if total_neural_points > int(
                experiment.document["budget"]["all_development_neural_point_ceiling"]
            ):
                raise StageADevelopmentError("development network-point ceiling exceeded")
            if execution["finite_volume_time_steps"] > int(
                experiment.document["budget"]["finite_volume_time_step_ceiling"]
            ):
                raise StageADevelopmentError("finite-volume time-step ceiling exceeded")
            if execution["finite_volume_solver_calls"] > int(
                experiment.document["budget"]["finite_volume_solver_call_ceiling"]
            ):
                raise StageADevelopmentError("finite-volume solver-call ceiling exceeded")
            if execution["finite_volume_cell_updates"] > int(
                experiment.document["budget"]["finite_volume_cell_update_ceiling"]
            ):
                raise StageADevelopmentError("finite-volume cell-update ceiling exceeded")
            status = SUCCESS_STATUS
        except Exception as error:
            failure = error
            status = FAILURE_STATUS
            _log(
                log_handle,
                "STAGE_A_DEVELOPMENT_FAILED",
                error_type=type(error).__name__,
                error_message=str(error),
            )

        total_neural_points = (
            execution["training_network_point_evaluations"]
            + execution["validation_network_point_evaluations"]
            + execution["metric_network_point_evaluations"]
        )
        summary: dict[str, Any] = {
            "schema_version": "PINN-LWR-WEPINN-STAGE-A-DEVELOPMENT-RESULT-v0.1",
            "status": status,
            "highest_permitted_success_status": SUCCESS_STATUS,
            "elapsed_seconds": time.perf_counter() - started,
            "execution_environment": {
                "operating_system": platform.system(),
                "device": str(device),
                "python": platform.python_version(),
                "numpy": str(np.__version__),
                "torch": str(torch.__version__),
                "cuda_runtime": (
                    str(torch.version.cuda) if torch.version.cuda is not None else None
                ),
                "gpu_name": (
                    torch.cuda.get_device_name(device) if device.type == "cuda" else None
                ),
            },
            "upstream": {
                "head": checkout.head,
                "tracked_worktree_clean": checkout.tracked_worktree_clean,
                "module_origins": bindings.module_origins,
            },
            "source_parity_preflight": {
                "schema_version": preflight["schema_version"],
                "status": preflight["status"],
                "optimizer_steps": preflight["budget"]["actual_optimizer_steps"],
                "network_point_evaluations": preflight["budget"][
                    "actual_network_point_evaluations"
                ],
                "excluded_from_development_budget": True,
            },
            "budget_interpretation": {
                "adam_steps_per_method_scenario_are_a_ceiling": True,
                "early_stopping_is_source_faithful": True,
                "optimizer_step_ceiling_is_equal_across_neural_methods": True,
                "network_point_evaluations_are_not_equal_across_neural_methods": True,
                "accuracy_and_computational_work_must_be_interpreted_separately": True,
            },
            "budget": {
                **experiment.document["budget"],
                "actual_optimizer_steps": execution["optimizer_steps"],
                "actual_scheduler_steps": execution["scheduler_steps"],
                "actual_training_network_point_evaluations": execution[
                    "training_network_point_evaluations"
                ],
                "actual_validation_network_point_evaluations": execution[
                    "validation_network_point_evaluations"
                ],
                "actual_metric_network_point_evaluations": execution[
                    "metric_network_point_evaluations"
                ],
                "actual_all_neural_network_point_evaluations": total_neural_points,
                "actual_validation_calls": execution["validation_calls"],
                "actual_finite_volume_solver_calls": execution[
                    "finite_volume_solver_calls"
                ],
                "actual_finite_volume_time_steps": execution["finite_volume_time_steps"],
                "actual_finite_volume_cell_updates": execution[
                    "finite_volume_cell_updates"
                ],
                "actual_analytic_truth_point_evaluations": execution[
                    "analytic_truth_point_evaluations"
                ],
                "actual_lbfgs_steps": execution["lbfgs_steps"],
            },
            "scenarios": scenario_results,
            "aggregate_methods": (
                _aggregate_method_metrics(scenario_results)
                if len(scenario_results) == len(source_contract.scenarios)
                else {}
            ),
            "claim_boundary": experiment.document["claim_boundary"],
        }
        if failure is not None:
            summary["failure"] = {
                "type": type(failure).__name__,
                "message": str(failure),
            }
        _write_json_exclusive(summary_path, summary)
        _log(
            log_handle,
            "STAGE_A_DEVELOPMENT_FINISHED",
            status=status,
            completed_scenarios=len(scenario_results),
            actual_optimizer_steps=execution["optimizer_steps"],
            actual_network_point_evaluations=total_neural_points,
        )

    produced = {path.name for path in destination.iterdir()}
    if produced != {"run.log", "run-summary.json"}:
        raise StageADevelopmentError(f"unexpected output files: {sorted(produced)}")
    if failure is not None:
        raise StageADevelopmentError(str(failure)) from failure
    return summary
