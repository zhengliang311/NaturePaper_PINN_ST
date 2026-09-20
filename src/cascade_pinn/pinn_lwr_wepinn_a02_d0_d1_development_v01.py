"""A02-only strong-PINN collapse diagnostic and reusable D1 result contract.

The D0 experiment reuses the consumed Stage-A A02 scenario.  It compares the
pinned upstream StandardPINN with its original hard output clamp against the
same architecture, optimizer and sample stream using a differentiable sigmoid
density bound.  No WE-PINN training is part of D0.

The state/provenance helpers are intentionally method-generic so a later D1
cohort can evaluate the terminal state before restoring the complete best
evaluation state, including the WE-PINN temperature when that method is used.
Importing this module performs no optimization and imports neither torch nor an
upstream WE-PINNs module.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
import platform
import re
import time
from typing import Any, Callable

import numpy as np

from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    AdapterScenario,
    SourceAdapterContract,
    load_source_adapter_contract,
)
from cascade_pinn import pinn_lwr_wepinn_stage_a_development_v01 as stage_a


SERVER_ACK = "RUN_PINN_LWR_WEPINN_A02_D0_D1_DEVELOPMENT_ON_DECLARED_LINUX_SERVER"
SUCCESS_STATUS = "A02_D0_COLLAPSE_DIAGNOSTIC_COMPLETED"
FAILURE_STATUS = "A02_D0_COLLAPSE_DIAGNOSTIC_FAILED"
SCHEMA_VERSION = "PINN-LWR-WEPINN-A02-D0-D1-DEVELOPMENT-v0.1"
RUNNER_REVISION = "PINN-LWR-WEPINN-A02-D0-D1-RUNNER-v0.1"
HARD_METHOD = "STANDARD_PINN_ORIGINAL_HARD_CLAMP"
BOUNDED_METHOD = "STANDARD_PINN_DIFFERENTIABLE_SIGMOID_BOUND"
METHOD_ORDER = (HARD_METHOD, BOUNDED_METHOD)
FIXED_SEEDS = (
    26200102,
    26210102,
    26220102,
    26230102,
    26240102,
    26250102,
    26260102,
    26270102,
)
STANDARD_POINTS_PER_LOSS_CALL = stage_a.STANDARD_POINTS_PER_LOSS_CALL
METRIC_POINTS_PER_STATE = stage_a.METRIC_POINTS_PER_METHOD_SCENARIO
ZERO_FIELD_TOLERANCE = 1e-7
PROJECT_REVISION_PATTERN = re.compile(r"[0-9a-f]{40}")


class A02D0D1DevelopmentError(RuntimeError):
    """Raised when the prospective contract or one diagnostic run fails."""


@dataclass(frozen=True)
class A02D0D1Experiment:
    document: dict[str, Any]
    stage_a_experiment: stage_a.StageAExperiment
    scenario: AdapterScenario
    seeds: tuple[int, ...]

    @property
    def source_contract(self) -> SourceAdapterContract:
        return self.stage_a_experiment.source_contract


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise A02D0D1DevelopmentError(f"{key} must be an object")
    return value


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise A02D0D1DevelopmentError(f"{name} must equal {expected!r}")


def _expected_budget() -> dict[str, object]:
    training_count = len(FIXED_SEEDS) * len(METHOD_ORDER)
    steps = 2000
    validation_calls = 1 + steps // 200
    state_count = training_count * 2
    training_points = training_count * steps * STANDARD_POINTS_PER_LOSS_CALL
    validation_points = (
        training_count * validation_calls * STANDARD_POINTS_PER_LOSS_CALL
    )
    diagnostic_points = state_count * STANDARD_POINTS_PER_LOSS_CALL
    metric_points = state_count * METRIC_POINTS_PER_STATE
    return {
        "seed_count": len(FIXED_SEEDS),
        "method_count": len(METHOD_ORDER),
        "neural_training_count": training_count,
        "optimizer_step_ceiling": training_count * steps,
        "scheduler_step_ceiling": training_count * steps,
        "validation_call_ceiling": training_count * validation_calls,
        "training_network_point_ceiling": training_points,
        "validation_network_point_ceiling": validation_points,
        "state_diagnostic_network_point_ceiling": diagnostic_points,
        "state_metric_network_point_ceiling": metric_points,
        "all_neural_network_point_ceiling": (
            training_points + validation_points + diagnostic_points + metric_points
        ),
        "state_evaluation_count": state_count,
        "component_gradient_backward_call_ceiling": state_count * 3,
        "analytic_truth_point_evaluations": 1500,
        "finite_volume_space_cells": 800,
        "finite_volume_cfl": 0.9,
        "finite_volume_solver_call_ceiling": 2,
        "finite_volume_time_step_ceiling": 321,
        "finite_volume_cell_update_ceiling": 256800,
        "lbfgs_step_ceiling": 0,
        "equal_optimizer_step_ceiling_across_methods": True,
        "equal_network_point_ceiling_across_methods": True,
    }


def load_a02_d0_d1_experiment(
    path: str | Path,
    stage_a_experiment: stage_a.StageAExperiment,
) -> A02D0D1Experiment:
    """Load and reconcile the fixed two-arm, eight-seed diagnostic."""

    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise A02D0D1DevelopmentError("experiment config root must be an object")
    for key, expected in {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": SCHEMA_VERSION,
        "status": "PROSPECTIVE_NOT_EXECUTED",
        "scope": "A02_CONSUMED_DEVELOPMENT_COLLAPSE_DIAGNOSTIC_ONLY",
        "source_adapter_schema": stage_a_experiment.source_contract.document[
            "schema_version"
        ],
        "stage_a_experiment_schema": stage_a_experiment.document["schema_version"],
        "runner_revision": RUNNER_REVISION,
    }.items():
        _exact(document.get(key), expected, name=key)

    scenario_contract = _mapping(document, "scenario")
    _exact(scenario_contract.get("scenario_id"), "LWR-SF-A02", name="scenario.scenario_id")
    _exact(
        scenario_contract.get("already_consumed_development_scenario"),
        True,
        name="scenario.already_consumed_development_scenario",
    )
    _exact(
        scenario_contract.get("future_confirmation_eligible"),
        False,
        name="scenario.future_confirmation_eligible",
    )
    scenario = next(
        (
            row
            for row in stage_a_experiment.source_contract.scenarios
            if row.scenario_id == "LWR-SF-A02"
        ),
        None,
    )
    if scenario is None:
        raise A02D0D1DevelopmentError("source adapter no longer contains A02")

    _exact(document.get("method_order"), list(METHOD_ORDER), name="method_order")
    _exact(document.get("fixed_seeds"), list(FIXED_SEEDS), name="fixed_seeds")
    training = _mapping(document, "training")
    source_optimization = stage_a_experiment.source_contract.document[
        "preserved_upstream_profile"
    ]["optimization"]
    for key, expected in {
        "adam_step_ceiling_per_method_seed": source_optimization["adam_steps"],
        "cosine_scheduler_steps_with_optimizer": True,
        "gradient_clip_norm": source_optimization["gradient_clip_norm"],
        "lbfgs_enabled": False,
        "early_stopping_enabled": source_optimization["early_stopping"],
        "early_stopping_patience": source_optimization["early_stopping_patience"],
        "validation_every_steps": source_optimization["validation_every_steps"],
        "reset_same_seed_immediately_before_each_method": True,
        "same_architecture_optimizer_and_sampling_profile": True,
        "fixed_method_order": True,
    }.items():
        _exact(training.get(key), expected, name=f"training.{key}")

    _exact(
        document.get("output_maps"),
        {
            HARD_METHOD: "clamp(raw,0,rho_j)",
            BOUNDED_METHOD: "rho_j*sigmoid(raw)",
        },
        name="output_maps",
    )
    diagnostics = _mapping(document, "diagnostics")
    _exact(
        diagnostics.get("evaluation_state_order"),
        ["TERMINAL_OPTIMIZER_STATE", "FULL_BEST_VALIDATION_STATE"],
        name="diagnostics.evaluation_state_order",
    )
    _exact(
        diagnostics.get("snapshot_times"),
        list(stage_a_experiment.snapshot_times),
        name="diagnostics.snapshot_times",
    )
    _exact(
        diagnostics.get("pointwise_grid_size"),
        stage_a_experiment.evaluation_grid_size,
        name="diagnostics.pointwise_grid_size",
    )
    _exact(diagnostics.get("positive_time_error_is_primary"), True, name="diagnostics.positive_time_error_is_primary")
    _exact(diagnostics.get("t0_error_reported_separately"), True, name="diagnostics.t0_error_reported_separately")
    _exact(
        diagnostics.get("activation_records"),
        [
            "RAW_BELOW_ZERO_FRACTION",
            "RAW_AT_ZERO_FRACTION",
            "RAW_BETWEEN_ZERO_AND_JAM_FRACTION",
            "RAW_AT_JAM_FRACTION",
            "RAW_ABOVE_JAM_FRACTION",
            "OUTPUT_AT_ZERO_FRACTION",
            "OUTPUT_STRICTLY_INSIDE_DOMAIN_FRACTION",
            "OUTPUT_AT_JAM_FRACTION",
        ],
        name="diagnostics.activation_records",
    )
    _exact(
        diagnostics.get("activation_probe_domains"),
        [
            "FIXED_COMPONENT_DIAGNOSTIC_POINTS",
            "FIXED_ANALYTIC_METRIC_GRID",
        ],
        name="diagnostics.activation_probe_domains",
    )
    _exact(
        diagnostics.get("raw_activation_interpretation"),
        "PRE_BOUND_TRANSFORM_NUMERICAL_COORDINATE_NOT_PHYSICAL_DENSITY",
        name="diagnostics.raw_activation_interpretation",
    )
    _exact(
        diagnostics.get("component_gradient_records"),
        [
            "PDE_LOSS_GRADIENT",
            "INITIAL_LOSS_GRADIENT",
            "BOUNDARY_LOSS_GRADIENT",
        ],
        name="diagnostics.component_gradient_records",
    )
    _exact(
        diagnostics.get("zero_field_collapse_definition"),
        "maximum_density_on_fixed_analytic_metric_grid_le_1e-7",
        name="diagnostics.zero_field_collapse_definition",
    )
    _exact(
        diagnostics.get("shock_non_detection_rule"),
        "RECORD_NULL_AND_DETECTION_FALSE_WITHOUT_IMPUTATION",
        name="diagnostics.shock_non_detection_rule",
    )

    d1 = _mapping(document, "d1_result_contract")
    for key in (
        "terminal_evaluation_precedes_any_restore",
        "best_state_restore_includes_model_state_dict",
        "best_state_restore_includes_method_auxiliary_state",
    ):
        _exact(d1.get(key), True, name=f"d1_result_contract.{key}")
    _exact(
        d1.get("we_auxiliary_state_if_present"),
        ["temperature"],
        name="d1_result_contract.we_auxiliary_state_if_present",
    )
    _exact(
        d1.get("required_provenance_fields"),
        [
            "project_revision",
            "runner_revision",
            "source_adapter_revision",
            "stage_a_experiment_revision",
            "upstream_head",
            "upstream_module_origins",
        ],
        name="d1_result_contract.required_provenance_fields",
    )
    _exact(
        d1.get("required_finite_volume_log_events"),
        [
            "FINITE_VOLUME_CALL_STARTED",
            "FINITE_VOLUME_CALL_COMPLETED_OR_FAILED",
            "FINITE_VOLUME_REFERENCE_COMPLETED_OR_FAILED",
        ],
        name="d1_result_contract.required_finite_volume_log_events",
    )
    _exact(d1.get("we_training_in_d0"), False, name="d1_result_contract.we_training_in_d0")
    _exact(document.get("budget"), _expected_budget(), name="budget")

    outcomes = _mapping(document, "prospective_outcomes")
    _exact(
        outcomes.get("paired_zero_field_state"),
        "FULL_BEST_VALIDATION_STATE",
        name="prospective_outcomes.paired_zero_field_state",
    )
    _exact(
        outcomes.get("per_seed_exhaustive_pairing"),
        [
            "HARD_ONLY_ZERO_FIELD",
            "DIFFERENTIABLE_ONLY_ZERO_FIELD",
            "BOTH_ZERO_FIELD",
            "NEITHER_ZERO_FIELD",
        ],
        name="prospective_outcomes.per_seed_exhaustive_pairing",
    )
    _exact(
        outcomes.get("aggregate_rule"),
        "REPORT_EXACT_COUNTS_FOR_ALL_FOUR_PAIRED_OUTCOMES",
        name="prospective_outcomes.aggregate_rule",
    )
    _exact(
        outcomes.get("seeds_are_algorithmic_stability_not_scientific_sample_size"),
        True,
        name="prospective_outcomes.seeds_are_algorithmic_stability_not_scientific_sample_size",
    )
    _exact(
        outcomes.get("activation_and_component_gradients_are_diagnostic_not_causal_proof"),
        True,
        name="prospective_outcomes.activation_and_component_gradients_are_diagnostic_not_causal_proof",
    )
    _exact(
        outcomes.get("no_seed_replacement_or_outcome_dependent_rerun"),
        True,
        name="prospective_outcomes.no_seed_replacement_or_outcome_dependent_rerun",
    )
    outputs = _mapping(document, "outputs")
    _exact(outputs.get("allowed_files"), ["run.log", "run-summary.json"], name="outputs.allowed_files")
    _exact(outputs.get("save_checkpoints"), False, name="outputs.save_checkpoints")
    _exact(outputs.get("save_field_trajectories"), False, name="outputs.save_field_trajectories")
    _exact(outputs.get("log_training_progress_every_steps"), 200, name="outputs.log_training_progress_every_steps")
    claims = _mapping(document, "claim_boundary")
    _exact(claims.get("highest_permitted_success_status"), SUCCESS_STATUS, name="claim_boundary.highest_permitted_success_status")
    for key in (
        "development_only",
    ):
        _exact(claims.get(key), True, name=f"claim_boundary.{key}")
    for key in (
        "gp1_decision_authorized",
        "holdout_claim_authorized",
        "method_superiority_claim_authorized",
        "city_scale_pinn_authorized",
        "discontinuous_flux_claim_authorized",
        "publication_claim_authorized",
    ):
        _exact(claims.get(key), False, name=f"claim_boundary.{key}")
    return A02D0D1Experiment(document, stage_a_experiment, scenario, FIXED_SEEDS)


def require_project_revision(value: object) -> str:
    """Validate the deployment revision recorded in result provenance."""

    if not isinstance(value, str) or PROJECT_REVISION_PATTERN.fullmatch(value) is None:
        raise A02D0D1DevelopmentError("project revision must be 40 lowercase hexadecimal characters")
    return value


def _as_numpy(value: Any) -> np.ndarray:
    detached = value.detach() if hasattr(value, "detach") else value
    host = detached.cpu() if hasattr(detached, "cpu") else detached
    return np.asarray(host, dtype=np.float64)


class OutputActivationProbe:
    """Observe pre-activation and bounded density values only when enabled."""

    def __init__(self, jam_density: float) -> None:
        self.jam_density = float(jam_density)
        self._label: str | None = None
        self._raw_parts: list[np.ndarray] = []
        self._output_parts: list[np.ndarray] = []

    @property
    def active(self) -> bool:
        return self._label is not None

    def begin(self, label: str) -> None:
        if self.active:
            raise A02D0D1DevelopmentError("activation probe is already active")
        if not isinstance(label, str) or not label:
            raise A02D0D1DevelopmentError("activation probe label must be nonempty")
        self._label = label
        self._raw_parts = []
        self._output_parts = []

    def observe(self, raw: Any, output: Any) -> None:
        if not self.active:
            return
        raw_array = _as_numpy(raw).reshape(-1)
        output_array = _as_numpy(output).reshape(-1)
        if raw_array.shape != output_array.shape:
            raise A02D0D1DevelopmentError("raw and activated outputs have different shapes")
        self._raw_parts.append(raw_array)
        self._output_parts.append(output_array)

    def abort(self) -> None:
        self._label = None
        self._raw_parts = []
        self._output_parts = []

    def finish(self, label: str) -> dict[str, Any]:
        if self._label != label:
            raise A02D0D1DevelopmentError("activation probe label changed")
        if not self._raw_parts:
            self.abort()
            raise A02D0D1DevelopmentError("activation probe observed no neural outputs")
        raw = np.concatenate(self._raw_parts)
        output = np.concatenate(self._output_parts)
        observed_label = self._label
        self.abort()
        if not np.all(np.isfinite(raw)) or not np.all(np.isfinite(output)):
            raise A02D0D1DevelopmentError("activation probe observed a non-finite value")
        tolerance = 1e-7
        if float(np.min(output)) < -tolerance or float(np.max(output)) > self.jam_density + tolerance:
            raise A02D0D1DevelopmentError("activated density left the invariant domain")
        count = int(raw.size)

        def fraction(mask: np.ndarray) -> float:
            return float(np.count_nonzero(mask) / count)

        return {
            "probe_label": observed_label,
            "point_count": count,
            "raw_minimum": float(np.min(raw)),
            "raw_maximum": float(np.max(raw)),
            "output_minimum": float(np.min(output)),
            "output_maximum": float(np.max(output)),
            "raw_below_zero_fraction": fraction(raw < 0.0),
            "raw_at_zero_fraction": fraction(raw == 0.0),
            "raw_between_zero_and_jam_fraction": fraction(
                (raw > 0.0) & (raw < self.jam_density)
            ),
            "raw_at_jam_fraction": fraction(raw == self.jam_density),
            "raw_above_jam_fraction": fraction(raw > self.jam_density),
            "output_at_zero_fraction": fraction(output == 0.0),
            "output_strictly_inside_domain_fraction": fraction(
                (output > 0.0) & (output < self.jam_density)
            ),
            "output_at_jam_fraction": fraction(output == self.jam_density),
        }


class DiagnosticLWRProblem(stage_a.HomogeneousTriangularLWRProblem):
    """Stage-A A02 problem with one of the two prospectively fixed output maps."""

    def __init__(self, *args: Any, method_id: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if method_id not in METHOD_ORDER:
            raise A02D0D1DevelopmentError(f"unsupported D0 method {method_id!r}")
        self.method_id = method_id
        self.activation_probe = OutputActivationProbe(self.contract.jam_density)

    def output_activation(self, raw: Any, x: Any) -> Any:
        del x
        if self.method_id == HARD_METHOD:
            output = self._torch.clamp(
                raw,
                min=0.0,
                max=self.contract.jam_density,
            )
        else:
            output = self.contract.jam_density * self._torch.sigmoid(raw)
        self.activation_probe.observe(raw, output)
        return output


def capture_complete_evaluation_state(model: Any) -> dict[str, Any]:
    """Capture model weights and evaluation-relevant method auxiliary state."""

    state = {
        "model_state_dict": copy.deepcopy(model.state_dict()),
        "method_auxiliary_state": {},
    }
    if hasattr(model, "temp"):
        state["method_auxiliary_state"]["we_temperature"] = copy.deepcopy(model.temp)
    return state


def _restore_method_auxiliary_state(model: Any, auxiliary: dict[str, Any]) -> None:
    if "we_temperature" in auxiliary:
        setter = getattr(model, "set_temperature", None)
        if not callable(setter):
            raise A02D0D1DevelopmentError(
                "captured WE temperature cannot be restored by this model"
            )
        setter(copy.deepcopy(auxiliary["we_temperature"]))


def restore_complete_best_state(
    *,
    stopper: Any,
    model: Any,
    captured_state: dict[str, Any],
) -> dict[str, Any]:
    """Restore official best weights, then all evaluation-relevant auxiliary state."""

    stopper.restore(model)
    auxiliary = captured_state["method_auxiliary_state"]
    _restore_method_auxiliary_state(model, auxiliary)
    observed = model.state_dict()
    expected = captured_state["model_state_dict"]
    if set(observed) != set(expected):
        raise A02D0D1DevelopmentError("restored model-state keys differ from captured best")
    for key in expected:
        left = observed[key]
        right = expected[key]
        equal = left.equal(right) if hasattr(left, "equal") else left == right
        if hasattr(equal, "item"):
            equal = bool(equal.item())
        if not bool(equal):
            raise A02D0D1DevelopmentError(
                f"official best restoration disagrees with captured state at {key}"
            )
    return complete_state_metadata(model)


def complete_state_metadata(model: Any) -> dict[str, Any]:
    temperature = getattr(model, "temp", None)
    if hasattr(temperature, "detach"):
        temperature = float(temperature.detach().cpu().item())
    elif temperature is not None:
        temperature = float(temperature)
    return {
        "we_temperature_present": hasattr(model, "temp"),
        "we_temperature": temperature,
    }


def paired_zero_field_outcome(hard: bool, bounded: bool) -> str:
    """Return the prospectively exhaustive per-seed paired outcome."""

    if hard and not bounded:
        return "HARD_ONLY_ZERO_FIELD"
    if bounded and not hard:
        return "DIFFERENTIABLE_ONLY_ZERO_FIELD"
    if hard and bounded:
        return "BOTH_ZERO_FIELD"
    return "NEITHER_ZERO_FIELD"


def _reset_seed(torch_module: Any, seed: int) -> None:
    np.random.seed(seed)
    torch_module.manual_seed(seed)
    if torch_module.cuda.is_available():
        torch_module.cuda.manual_seed_all(seed)


def _standard_common_inputs(
    *,
    problem: DiagnosticLWRProblem,
    experiment: A02D0D1Experiment,
    bindings: stage_a.ExtendedUpstreamBindings,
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
    }


def _gradient_component_summary(
    *,
    torch_module: Any,
    parameters: list[Any],
    gradients: tuple[Any | None, ...],
) -> dict[str, Any]:
    if len(parameters) != len(gradients):
        raise A02D0D1DevelopmentError("component-gradient parameter count drifted")
    tensors_with_gradient = 0
    tensors_with_nonzero_gradient = 0
    gradient_elements = 0
    nonzero_gradient_elements = 0
    squared_norm = 0.0
    maximum_absolute = 0.0
    for gradient in gradients:
        if gradient is None:
            continue
        detached = gradient.detach()
        if not bool(torch_module.isfinite(detached).all().item()):
            raise A02D0D1DevelopmentError("component gradient is non-finite")
        tensors_with_gradient += 1
        elements = int(detached.numel())
        nonzero = int(torch_module.count_nonzero(detached).detach().cpu().item())
        gradient_elements += elements
        nonzero_gradient_elements += nonzero
        if nonzero:
            tensors_with_nonzero_gradient += 1
        squared_norm += float(
            torch_module.sum(detached.to(dtype=torch_module.float64) ** 2)
            .detach()
            .cpu()
            .item()
        )
        maximum_absolute = max(
            maximum_absolute,
            float(torch_module.max(torch_module.abs(detached)).detach().cpu().item()),
        )
    norm = math.sqrt(squared_norm)
    if not math.isfinite(norm) or not math.isfinite(maximum_absolute):
        raise A02D0D1DevelopmentError("component-gradient summary is non-finite")
    return {
        "parameter_tensors_total": len(parameters),
        "parameter_tensors_with_gradient": tensors_with_gradient,
        "parameter_tensors_with_nonzero_gradient": tensors_with_nonzero_gradient,
        "gradient_elements": gradient_elements,
        "nonzero_gradient_elements": nonzero_gradient_elements,
        "l2_norm": norm,
        "maximum_absolute_component": maximum_absolute,
        "all_gradients_zero": nonzero_gradient_elements == 0,
    }


def _component_diagnostics(
    *,
    model: Any,
    problem: DiagnosticLWRProblem,
    bindings: stage_a.ExtendedUpstreamBindings,
    common: dict[str, Any],
    validation_x: Any,
    validation_t: Any,
    validation_ic_x: Any,
    validation_ic_t: Any,
    device: Any,
    torch_module: Any,
    counter: stage_a._ForwardCounter,
    execution: dict[str, int],
    state_label: str,
) -> dict[str, Any]:
    probe_label = f"{state_label}:FIXED_COMPONENT_DIAGNOSTIC_POINTS"
    before = counter.points
    problem.activation_probe.begin(probe_label)
    try:
        pde = torch_module.mean(
            bindings.pde_residual(model, problem, validation_x, validation_t) ** 2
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
        activation = problem.activation_probe.finish(probe_label)
    except Exception:
        problem.activation_probe.abort()
        stage_a._record_points(
            counter,
            before,
            "state_diagnostic_network_point_evaluations",
            execution,
        )
        raise
    stage_a._consume_points(
        counter,
        before,
        STANDARD_POINTS_PER_LOSS_CALL,
        "state_diagnostic_network_point_evaluations",
        execution,
    )
    if activation["point_count"] != STANDARD_POINTS_PER_LOSS_CALL:
        raise A02D0D1DevelopmentError(
            "component activation count does not match fixed diagnostic points"
        )
    losses = {"pde": pde, "initial": initial, "boundary": boundary}
    values = stage_a._finite_components(
        torch_module,
        losses,
        prefix=f"{state_label} component diagnostic",
    )
    parameters = [parameter for parameter in model.parameters() if parameter.requires_grad]
    if not parameters:
        raise A02D0D1DevelopmentError("standard PINN has no trainable parameters")
    gradients: dict[str, Any] = {}
    for name, component in losses.items():
        observed = torch_module.autograd.grad(
            component,
            parameters,
            retain_graph=False,
            create_graph=False,
            allow_unused=True,
        )
        execution["component_gradient_backward_calls"] += 1
        gradients[name] = _gradient_component_summary(
            torch_module=torch_module,
            parameters=parameters,
            gradients=observed,
        )
    return {
        "losses": values,
        "component_gradients": gradients,
        "activation": activation,
    }


def _state_metrics(
    *,
    model: Any,
    problem: DiagnosticLWRProblem,
    scenario: AdapterScenario,
    experiment: A02D0D1Experiment,
    analytic: dict[float, dict[str, Any]],
    torch_module: Any,
    device: Any,
    counter: stage_a._ForwardCounter,
    execution: dict[str, int],
    state_label: str,
) -> dict[str, Any]:
    probe_label = f"{state_label}:FIXED_ANALYTIC_METRIC_GRID"
    problem.activation_probe.begin(probe_label)
    try:
        metrics = stage_a._evaluate_neural_metrics(
            model=model,
            problem=problem,
            scenario=scenario,
            experiment=experiment.stage_a_experiment,
            analytic=analytic,
            torch_module=torch_module,
            device=device,
            counter=counter,
            execution=execution,
        )
        activation = problem.activation_probe.finish(probe_label)
    except Exception:
        problem.activation_probe.abort()
        raise
    if activation["point_count"] != METRIC_POINTS_PER_STATE:
        raise A02D0D1DevelopmentError(
            "metric activation count does not match the fixed analytic grid"
        )
    positive_rows = [row for row in metrics["per_snapshot"] if row["time"] > 0.0]
    initial_rows = [row for row in metrics["per_snapshot"] if row["time"] == 0.0]
    if len(positive_rows) != 2 or len(initial_rows) != 1:
        raise A02D0D1DevelopmentError("snapshot partition changed")
    metrics["positive_time_mean_relative_l1_error"] = float(
        np.mean([row["relative_l1_error"] for row in positive_rows])
    )
    metrics["t0_relative_l1_error"] = float(initial_rows[0]["relative_l1_error"])
    return {
        "metrics": metrics,
        "activation": activation,
        "zero_field_collapse": activation["output_maximum"] <= ZERO_FIELD_TOLERANCE,
        "shock_detected_snapshots": int(
            sum(
                row["observed_shock_position"] is not None
                for row in metrics["per_snapshot"]
            )
        ),
    }


def _evaluate_state(
    *,
    model: Any,
    problem: DiagnosticLWRProblem,
    scenario: AdapterScenario,
    experiment: A02D0D1Experiment,
    bindings: stage_a.ExtendedUpstreamBindings,
    common: dict[str, Any],
    analytic: dict[float, dict[str, Any]],
    validation_x: Any,
    validation_t: Any,
    validation_ic_x: Any,
    validation_ic_t: Any,
    torch_module: Any,
    device: Any,
    counter: stage_a._ForwardCounter,
    execution: dict[str, int],
    state_label: str,
    optimizer_step: int,
) -> dict[str, Any]:
    execution["state_evaluations"] += 1
    components = _component_diagnostics(
        model=model,
        problem=problem,
        bindings=bindings,
        common=common,
        validation_x=validation_x,
        validation_t=validation_t,
        validation_ic_x=validation_ic_x,
        validation_ic_t=validation_ic_t,
        device=device,
        torch_module=torch_module,
        counter=counter,
        execution=execution,
        state_label=state_label,
    )
    metrics = _state_metrics(
        model=model,
        problem=problem,
        scenario=scenario,
        experiment=experiment,
        analytic=analytic,
        torch_module=torch_module,
        device=device,
        counter=counter,
        execution=execution,
        state_label=state_label,
    )
    return {
        "state_label": state_label,
        "optimizer_step": optimizer_step,
        "complete_state_metadata": complete_state_metadata(model),
        "component_diagnostics": components,
        **metrics,
    }


def _validation_update_with_complete_state(
    *,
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
                "complete_state": capture_complete_evaluation_state(model),
            }
        )
    return should_stop


def _train_standard_variant(
    *,
    problem: DiagnosticLWRProblem,
    scenario: AdapterScenario,
    seed: int,
    method_id: str,
    experiment: A02D0D1Experiment,
    bindings: stage_a.ExtendedUpstreamBindings,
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
    common = _standard_common_inputs(
        problem=problem,
        experiment=experiment,
        bindings=bindings,
        device=device,
    )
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
    validation_x, validation_t = bindings.sample_interior(
        problem, n_interior, device
    )
    validation_ic_x, validation_ic_t = bindings.sample_ic(
        problem, n_initial, device
    )
    counter = stage_a._ForwardCounter(torch_module, experiment.source_contract.jam_density)
    hook = model.register_forward_hook(counter.hook)
    stopper = bindings.EarlyStopper(int(optimization["early_stopping_patience"]))

    def validate() -> tuple[float, dict[str, float]]:
        before = counter.points
        execution["validation_calls"] += 1
        try:
            pde = torch_module.mean(
                bindings.pde_residual(model, problem, validation_x, validation_t) ** 2
            )
            initial = torch_module.mean(
                (model(validation_ic_x, validation_ic_t) - problem.u0_torch(validation_ic_x))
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
            stage_a._record_points(
                counter,
                before,
                "validation_network_point_evaluations",
                execution,
            )
            raise
        stage_a._consume_points(
            counter,
            before,
            STANDARD_POINTS_PER_LOSS_CALL,
            "validation_network_point_evaluations",
            execution,
        )
        diagnostics = stage_a._finite_components(
            torch_module,
            {"pde": pde, "initial": initial, "boundary": boundary},
            prefix=f"{method_id} validation",
        )
        return float(sum(diagnostics.values())), diagnostics

    started, gpu_start, gpu_end = stage_a._start_timing(torch_module, device)
    best: dict[str, Any] = {}
    last_components: dict[str, float] | None = None
    last_gradient_norm: float | None = None
    realized_steps = 0
    validation_calls = 0
    stopping_reason = "OPTIMIZER_STEP_LIMIT_REACHED"
    terminal_state: dict[str, Any] | None = None
    best_state: dict[str, Any] | None = None
    try:
        initial_value, initial_diagnostics = validate()
        validation_calls += 1
        _validation_update_with_complete_state(
            stopper=stopper,
            model=model,
            value=initial_value,
            diagnostics=initial_diagnostics,
            step=0,
            best=best,
        )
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
                stage_a._record_points(
                    counter,
                    before,
                    "training_network_point_evaluations",
                    execution,
                )
                raise
            stage_a._consume_points(
                counter,
                before,
                STANDARD_POINTS_PER_LOSS_CALL,
                "training_network_point_evaluations",
                execution,
            )
            last_components = stage_a._finite_components(
                torch_module,
                {"pde": loss_pde, "initial": loss_ic, "boundary": loss_bc},
                prefix=f"{method_id} training",
            )
            last_gradient_norm = stage_a._optimizer_step(
                torch_module=torch_module,
                model=model,
                loss=loss_pde + loss_ic + loss_bc,
                optimizer=optimizer,
                scheduler=scheduler,
                clip_norm=float(optimization["gradient_clip_norm"]),
                execution=execution,
            )
            if realized_steps % interval == 0:
                value, diagnostics = validate()
                validation_calls += 1
                stage_a._log(
                    log_handle,
                    "NEURAL_METHOD_PROGRESS",
                    scenario_id=scenario.scenario_id,
                    seed=seed,
                    method_id=method_id,
                    optimizer_steps=realized_steps,
                    validation_loss=value,
                )
                if _validation_update_with_complete_state(
                    stopper=stopper,
                    model=model,
                    value=value,
                    diagnostics=diagnostics,
                    step=realized_steps,
                    best=best,
                ):
                    stopping_reason = "EARLY_STOPPING_PATIENCE_EXHAUSTED"
                    break
        if not best:
            raise A02D0D1DevelopmentError("no best validation state was captured")
        # D1 ordering contract: measure the terminal optimizer state before any
        # call that restores model parameters or method auxiliary state.
        terminal_state = _evaluate_state(
            model=model,
            problem=problem,
            scenario=scenario,
            experiment=experiment,
            bindings=bindings,
            common=common,
            analytic=analytic,
            validation_x=validation_x,
            validation_t=validation_t,
            validation_ic_x=validation_ic_x,
            validation_ic_t=validation_ic_t,
            torch_module=torch_module,
            device=device,
            counter=counter,
            execution=execution,
            state_label="TERMINAL_OPTIMIZER_STATE",
            optimizer_step=realized_steps,
        )
        restored_metadata = restore_complete_best_state(
            stopper=stopper,
            model=model,
            captured_state=best["complete_state"],
        )
        best_state = _evaluate_state(
            model=model,
            problem=problem,
            scenario=scenario,
            experiment=experiment,
            bindings=bindings,
            common=common,
            analytic=analytic,
            validation_x=validation_x,
            validation_t=validation_t,
            validation_ic_x=validation_ic_x,
            validation_ic_t=validation_ic_t,
            torch_module=torch_module,
            device=device,
            counter=counter,
            execution=execution,
            state_label="FULL_BEST_VALIDATION_STATE",
            optimizer_step=int(best["step"]),
        )
        if best_state["complete_state_metadata"] != restored_metadata:
            raise A02D0D1DevelopmentError("best-state auxiliary metadata changed during evaluation")
    finally:
        timing = stage_a._finish_timing(torch_module, device, started, gpu_start, gpu_end)
        hook.remove()
    if (
        last_components is None
        or last_gradient_norm is None
        or terminal_state is None
        or best_state is None
    ):
        raise A02D0D1DevelopmentError(
            f"{method_id} did not complete its fixed training and state-evaluation path"
        )
    expected_points = (
        realized_steps * STANDARD_POINTS_PER_LOSS_CALL
        + validation_calls * STANDARD_POINTS_PER_LOSS_CALL
        + 2 * STANDARD_POINTS_PER_LOSS_CALL
        + 2 * METRIC_POINTS_PER_STATE
    )
    if counter.points != expected_points:
        raise A02D0D1DevelopmentError(
            f"{method_id} realized point accounting drifted"
        )
    return {
        "method_id": method_id,
        "seed": seed,
        "output_map": experiment.document["output_maps"][method_id],
        "optimizer_step_ceiling": steps,
        "realized_optimizer_steps": realized_steps,
        "scheduler_steps": realized_steps,
        "validation_calls": validation_calls,
        "best_validation_step": int(best["step"]),
        "best_validation_loss": float(best["loss"]),
        "best_validation_diagnostics": best["diagnostics"],
        "last_training_components": last_components,
        "last_gradient_norm_before_clip": last_gradient_norm,
        "stopping_reason": stopping_reason,
        "training_network_point_evaluations": (
            realized_steps * STANDARD_POINTS_PER_LOSS_CALL
        ),
        "validation_network_point_evaluations": (
            validation_calls * STANDARD_POINTS_PER_LOSS_CALL
        ),
        "state_diagnostic_network_point_evaluations": (
            2 * STANDARD_POINTS_PER_LOSS_CALL
        ),
        "state_metric_network_point_evaluations": 2 * METRIC_POINTS_PER_STATE,
        "total_network_point_evaluations": counter.points,
        "density_minimum_over_all_forwards": counter.minimum,
        "density_maximum_over_all_forwards": counter.maximum,
        "evaluation_order": [
            "TERMINAL_OPTIMIZER_STATE",
            "FULL_BEST_VALIDATION_STATE",
        ],
        "terminal_state": terminal_state,
        "best_state": best_state,
        "timing": timing,
    }


class _LoggedFVMCall:
    """Emit one start and one terminal event for every upstream FVM call."""

    def __init__(
        self,
        run_fvm: Callable[..., Any],
        log_handle: Any,
        scenario_id: str,
    ) -> None:
        self._run_fvm = run_fvm
        self._log_handle = log_handle
        self._scenario_id = scenario_id
        self.calls = 0

    def __call__(
        self,
        proxy: Any,
        save_times: list[float],
        cell_count: int,
        cfl: float,
    ) -> Any:
        self.calls += 1
        call_index = self.calls
        target_time = float(save_times[-1])
        before_steps = int(proxy.time_steps)
        stage_a._log(
            self._log_handle,
            "FINITE_VOLUME_CALL_STARTED",
            scenario_id=self._scenario_id,
            call_index=call_index,
            target_time=target_time,
            space_cells=cell_count,
            cfl=cfl,
        )
        try:
            result = self._run_fvm(proxy, save_times, cell_count, cfl)
        except Exception as error:
            stage_a._log(
                self._log_handle,
                "FINITE_VOLUME_CALL_FAILED",
                scenario_id=self._scenario_id,
                call_index=call_index,
                target_time=target_time,
                attempted_time_steps=int(proxy.time_steps) - before_steps,
                error_type=type(error).__name__,
                error_message=str(error),
            )
            raise
        stage_a._log(
            self._log_handle,
            "FINITE_VOLUME_CALL_COMPLETED",
            scenario_id=self._scenario_id,
            call_index=call_index,
            target_time=target_time,
            realized_time_steps=int(proxy.time_steps) - before_steps,
        )
        return result


def _run_logged_fvm_reference(
    *,
    problem: stage_a.HomogeneousTriangularLWRProblem,
    scenario: AdapterScenario,
    experiment: A02D0D1Experiment,
    bindings: stage_a.ExtendedUpstreamBindings,
    execution: dict[str, int],
    log_handle: Any,
) -> dict[str, Any]:
    logged = _LoggedFVMCall(bindings.run_fvm, log_handle, scenario.scenario_id)
    proxy_bindings = replace(bindings, run_fvm=logged)
    try:
        result = stage_a._run_finite_volume_reference(
            problem=problem,
            scenario=scenario,
            experiment=experiment.stage_a_experiment,
            bindings=proxy_bindings,
            execution=execution,
        )
    except Exception as error:
        stage_a._log(
            log_handle,
            "FINITE_VOLUME_REFERENCE_FAILED",
            scenario_id=scenario.scenario_id,
            completed_or_failed_calls=logged.calls,
            actual_time_steps=execution["finite_volume_time_steps"],
            error_type=type(error).__name__,
            error_message=str(error),
        )
        raise
    stage_a._log(
        log_handle,
        "FINITE_VOLUME_REFERENCE_COMPLETED",
        scenario_id=scenario.scenario_id,
        solver_calls=result["solver_calls"],
        time_steps=result["time_steps"],
        cell_updates=result["cell_updates"],
    )
    return result


def _empty_execution() -> dict[str, int]:
    return {
        "optimizer_steps": 0,
        "scheduler_steps": 0,
        "training_network_point_evaluations": 0,
        "validation_network_point_evaluations": 0,
        "state_diagnostic_network_point_evaluations": 0,
        "metric_network_point_evaluations": 0,
        "validation_calls": 0,
        "state_evaluations": 0,
        "component_gradient_backward_calls": 0,
        "finite_volume_solver_calls": 0,
        "finite_volume_time_steps": 0,
        "finite_volume_cell_updates": 0,
        "analytic_truth_point_evaluations": 0,
        "lbfgs_steps": 0,
    }


def _aggregate_results(seed_results: list[dict[str, Any]]) -> dict[str, Any]:
    outcome_counts = {
        "HARD_ONLY_ZERO_FIELD": 0,
        "DIFFERENTIABLE_ONLY_ZERO_FIELD": 0,
        "BOTH_ZERO_FIELD": 0,
        "NEITHER_ZERO_FIELD": 0,
    }
    for row in seed_results:
        outcome_counts[row["paired_zero_field_outcome"]] += 1
    methods: dict[str, Any] = {}
    for method_id in METHOD_ORDER:
        rows = [row["methods"][method_id] for row in seed_results]
        methods[method_id] = {
            "completed_seeds": len(rows),
            "realized_optimizer_steps": sum(
                row["realized_optimizer_steps"] for row in rows
            ),
            "network_point_evaluations": sum(
                row["total_network_point_evaluations"] for row in rows
            ),
            "best_state_zero_field_count": sum(
                bool(row["best_state"]["zero_field_collapse"]) for row in rows
            ),
            "terminal_state_zero_field_count": sum(
                bool(row["terminal_state"]["zero_field_collapse"]) for row in rows
            ),
            "mean_best_positive_time_relative_l1_error": float(
                np.mean(
                    [
                        row["best_state"]["metrics"][
                            "positive_time_mean_relative_l1_error"
                        ]
                        for row in rows
                    ]
                )
            ),
            "wall_seconds": float(sum(row["timing"]["wall_seconds"] for row in rows)),
            "gpu_seconds": (
                float(sum(row["timing"]["gpu_seconds"] for row in rows))
                if rows
                and all(row["timing"]["gpu_seconds"] is not None for row in rows)
                else None
            ),
        }
    return {
        "paired_zero_field_outcome_counts": outcome_counts,
        "methods": methods,
        "interpretation": (
            "Exact development counts only; activation and component-gradient "
            "associations do not establish a causal collapse mechanism."
        ),
    }


def _assert_budget(experiment: A02D0D1Experiment, execution: dict[str, int]) -> int:
    budget = experiment.document["budget"]
    checks = {
        "optimizer_steps": "optimizer_step_ceiling",
        "scheduler_steps": "scheduler_step_ceiling",
        "validation_calls": "validation_call_ceiling",
        "training_network_point_evaluations": "training_network_point_ceiling",
        "validation_network_point_evaluations": "validation_network_point_ceiling",
        "state_diagnostic_network_point_evaluations": "state_diagnostic_network_point_ceiling",
        "metric_network_point_evaluations": "state_metric_network_point_ceiling",
        "state_evaluations": "state_evaluation_count",
        "component_gradient_backward_calls": "component_gradient_backward_call_ceiling",
        "finite_volume_solver_calls": "finite_volume_solver_call_ceiling",
        "finite_volume_time_steps": "finite_volume_time_step_ceiling",
        "finite_volume_cell_updates": "finite_volume_cell_update_ceiling",
        "analytic_truth_point_evaluations": "analytic_truth_point_evaluations",
        "lbfgs_steps": "lbfgs_step_ceiling",
    }
    for actual_key, ceiling_key in checks.items():
        actual = int(execution[actual_key])
        ceiling = int(budget[ceiling_key])
        if actual > ceiling:
            raise A02D0D1DevelopmentError(
                f"{actual_key} used {actual}, above fixed ceiling {ceiling}"
            )
    if execution["optimizer_steps"] != execution["scheduler_steps"]:
        raise A02D0D1DevelopmentError("optimizer and scheduler step counts differ")
    total_neural_points = sum(
        execution[key]
        for key in (
            "training_network_point_evaluations",
            "validation_network_point_evaluations",
            "state_diagnostic_network_point_evaluations",
            "metric_network_point_evaluations",
        )
    )
    if total_neural_points > int(budget["all_neural_network_point_ceiling"]):
        raise A02D0D1DevelopmentError("all-neural network-point ceiling exceeded")
    return total_neural_points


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


def run_a02_d0_d1_development(
    *,
    experiment_config_path: str | Path,
    stage_a_config_path: str | Path,
    source_contract_path: str | Path,
    preflight_summary_path: str | Path,
    output_dir: str | Path,
    upstream_root: str | Path,
    device_text: str,
    project_revision: str,
) -> dict[str, Any]:
    """Run the fixed A02 D0 diagnostic on one explicitly acknowledged server."""

    project_revision = require_project_revision(project_revision)
    source_contract = load_source_adapter_contract(source_contract_path)
    stage_a_experiment = stage_a.load_stage_a_experiment(
        stage_a_config_path, source_contract
    )
    experiment = load_a02_d0_d1_experiment(
        experiment_config_path, stage_a_experiment
    )
    preflight = stage_a.validate_source_parity_preflight(
        preflight_summary_path, stage_a_experiment
    )
    checkout = stage_a.inspect_upstream_checkout(upstream_root, source_contract)
    try:
        base_bindings = stage_a.import_upstream_bindings(checkout.root)
        bindings = stage_a.import_extended_upstream_bindings(
            checkout.root, base_bindings
        )
    except stage_a.SourceParityPreflightError as error:
        raise A02D0D1DevelopmentError(str(error)) from error

    # Deliberately deferred until the command-line runner has enforced Linux and
    # the explicit server acknowledgement.
    import torch

    device = stage_a._configure_torch(torch, device_text)
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=False)
    log_path = destination / "run.log"
    summary_path = destination / "run-summary.json"
    execution = _empty_execution()
    seed_results: list[dict[str, Any]] = []
    failure: Exception | None = None
    finite_volume_result: dict[str, Any] | None = None
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        stage_a._log(
            log_handle,
            "A02_D0_DIAGNOSTIC_STARTED",
            project_revision=project_revision,
            runner_revision=RUNNER_REVISION,
            source_adapter_revision=source_contract.document["schema_version"],
            stage_a_experiment_revision=stage_a_experiment.document["schema_version"],
            upstream_head=checkout.head,
            scenario_id=experiment.scenario.scenario_id,
            seed_count=len(experiment.seeds),
            method_order=list(METHOD_ORDER),
            device=str(device),
        )
        try:
            reference_problem = stage_a.HomogeneousTriangularLWRProblem(
                source_contract,
                experiment.scenario,
                torch_module=torch,
                numpy_module=np,
            )
            analytic = stage_a._build_analytic_reference(
                stage_a_experiment, experiment.scenario
            )
            execution["analytic_truth_point_evaluations"] += (
                len(stage_a_experiment.snapshot_times)
                * stage_a_experiment.evaluation_grid_size
            )
            finite_volume_result = _run_logged_fvm_reference(
                problem=reference_problem,
                scenario=experiment.scenario,
                experiment=experiment,
                bindings=bindings,
                execution=execution,
                log_handle=log_handle,
            )
            for seed in experiment.seeds:
                methods: dict[str, Any] = {}
                for method_id in METHOD_ORDER:
                    _reset_seed(torch, seed)
                    problem = DiagnosticLWRProblem(
                        source_contract,
                        experiment.scenario,
                        torch_module=torch,
                        numpy_module=np,
                        method_id=method_id,
                    )
                    methods[method_id] = _train_standard_variant(
                        problem=problem,
                        scenario=experiment.scenario,
                        seed=seed,
                        method_id=method_id,
                        experiment=experiment,
                        bindings=bindings,
                        analytic=analytic,
                        torch_module=torch,
                        device=device,
                        execution=execution,
                        log_handle=log_handle,
                    )
                    stage_a._log(
                        log_handle,
                        "NEURAL_METHOD_COMPLETED",
                        scenario_id=experiment.scenario.scenario_id,
                        seed=seed,
                        method_id=method_id,
                        realized_optimizer_steps=methods[method_id][
                            "realized_optimizer_steps"
                        ],
                        total_network_point_evaluations=methods[method_id][
                            "total_network_point_evaluations"
                        ],
                        terminal_zero_field=methods[method_id]["terminal_state"][
                            "zero_field_collapse"
                        ],
                        best_zero_field=methods[method_id]["best_state"][
                            "zero_field_collapse"
                        ],
                    )
                paired_outcome = paired_zero_field_outcome(
                    bool(methods[HARD_METHOD]["best_state"]["zero_field_collapse"]),
                    bool(
                        methods[BOUNDED_METHOD]["best_state"][
                            "zero_field_collapse"
                        ]
                    ),
                )
                seed_results.append(
                    {
                        "seed": seed,
                        "paired_zero_field_outcome": paired_outcome,
                        "methods": methods,
                    }
                )
                stage_a._log(
                    log_handle,
                    "PAIRED_SEED_COMPLETED",
                    scenario_id=experiment.scenario.scenario_id,
                    seed=seed,
                    paired_zero_field_outcome=paired_outcome,
                )
            total_neural_points = _assert_budget(experiment, execution)
            status = SUCCESS_STATUS
        except Exception as error:
            failure = error
            status = FAILURE_STATUS
            total_neural_points = sum(
                execution[key]
                for key in (
                    "training_network_point_evaluations",
                    "validation_network_point_evaluations",
                    "state_diagnostic_network_point_evaluations",
                    "metric_network_point_evaluations",
                )
            )
            stage_a._log(
                log_handle,
                "A02_D0_DIAGNOSTIC_FAILED",
                error_type=type(error).__name__,
                error_message=str(error),
            )

        summary: dict[str, Any] = {
            "schema_version": "PINN-LWR-WEPINN-A02-D0-D1-DEVELOPMENT-RESULT-v0.1",
            "status": status,
            "highest_permitted_success_status": SUCCESS_STATUS,
            "elapsed_seconds": time.perf_counter() - started,
            "provenance": {
                "project_revision": project_revision,
                "runner_revision": RUNNER_REVISION,
                "source_adapter_revision": source_contract.document["schema_version"],
                "stage_a_experiment_revision": stage_a_experiment.document[
                    "schema_version"
                ],
                "upstream_head": checkout.head,
                "upstream_tracked_worktree_clean": checkout.tracked_worktree_clean,
                "upstream_module_origins": bindings.module_origins,
            },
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
            "source_parity_preflight": {
                "schema_version": preflight["schema_version"],
                "status": preflight["status"],
                "optimizer_steps": preflight["budget"]["actual_optimizer_steps"],
                "network_point_evaluations": preflight["budget"][
                    "actual_network_point_evaluations"
                ],
                "excluded_from_d0_budget": True,
            },
            "scenario": {
                "scenario_id": experiment.scenario.scenario_id,
                "family": experiment.scenario.family,
                "left_density": experiment.scenario.left_density,
                "right_density": experiment.scenario.right_density,
                "discontinuity": experiment.scenario.discontinuity,
                "shock_speed": source_contract.shock_speed(experiment.scenario),
                "already_consumed_development_scenario": True,
                "future_confirmation_eligible": False,
            },
            "method_order": list(METHOD_ORDER),
            "fixed_seeds": list(experiment.seeds),
            "finite_volume_reference": finite_volume_result,
            "diagnostic_contract": experiment.document["diagnostics"],
            "budget": {
                **experiment.document["budget"],
                **{f"actual_{key}": value for key, value in execution.items()},
                "actual_all_neural_network_point_evaluations": total_neural_points,
            },
            "seed_results": seed_results,
            "aggregate": (
                _aggregate_results(seed_results)
                if len(seed_results) == len(experiment.seeds)
                else {}
            ),
            "prospective_outcomes": experiment.document["prospective_outcomes"],
            "d1_result_contract": experiment.document["d1_result_contract"],
            "claim_boundary": experiment.document["claim_boundary"],
        }
        if failure is not None:
            summary["failure"] = {
                "type": type(failure).__name__,
                "message": str(failure),
            }
        _write_json_exclusive(summary_path, summary)
        stage_a._log(
            log_handle,
            "A02_D0_DIAGNOSTIC_FINISHED",
            status=status,
            completed_seed_pairs=len(seed_results),
            actual_optimizer_steps=execution["optimizer_steps"],
            actual_network_point_evaluations=total_neural_points,
        )

    produced = {path.name for path in destination.iterdir()}
    if produced != {"run.log", "run-summary.json"}:
        raise A02D0D1DevelopmentError(f"unexpected output files: {sorted(produced)}")
    if failure is not None:
        raise A02D0D1DevelopmentError(str(failure)) from failure
    return summary
