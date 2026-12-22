"""Fixed contracts and diagnostics for the moving-shock PINN vertical slice.

This module contains no training side effect and does not import PyTorch.  The
server runner owns the trainable models.  Keeping the contract and diagnostic
math here lets local tests validate the experiment without performing a PINN
optimizer step or a traffic simulation.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.scenarios import RiemannProblem


SCHEMA_VERSION = "PINN-MOVING-SHOCK-VERTICAL-SLICE-v0.1"
EXPERIMENT_SCOPE = "SINGLE_CLASS_DEVELOPMENT_VERTICAL_SLICE"
HIGHEST_RESULT_STATUS = "DEVELOPMENT_COMPLETED"
METHOD_IDS = ("STANDARD_STRONG_FORM_PINN", "WEAK_CV_ENTROPY_CANDIDATE")
ALLOWED_OUTPUT_FILES = ("run-summary.json", "run.log")
REQUIRED_PRELAUNCH_ENVIRONMENT = {"CUBLAS_WORKSPACE_CONFIG": ":4096:8"}


class VerticalSliceContractError(ValueError):
    """Raised when the result-before-training experiment contract is inconsistent."""


@dataclass(frozen=True, slots=True)
class MovingShockScenario:
    """One fixed, strictly compressive, cross-critical Riemann shock."""

    scenario_id: str
    left_density: float
    right_density: float
    discontinuity: float
    seed: int

    def problem(self, fd: TriangularFundamentalDiagram) -> RiemannProblem:
        return RiemannProblem(
            fd=fd,
            left_density=self.left_density,
            right_density=self.right_density,
            discontinuity=self.discontinuity,
        )


@dataclass(frozen=True, slots=True)
class FixedVerticalSlice:
    """Validated immutable view of the JSON experiment document."""

    document: dict[str, Any]
    fd: TriangularFundamentalDiagram
    domain_length: float
    final_time: float
    scenarios: tuple[MovingShockScenario, ...]


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise VerticalSliceContractError(f"{key} must be an object")
    return value


def _positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise VerticalSliceContractError(f"{name} must be a positive integer")
    return value


def _finite_float(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise VerticalSliceContractError(f"{name} must be a real number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise VerticalSliceContractError(f"{name} must be a real number") from exc
    if not math.isfinite(number) or (positive and number <= 0.0):
        qualifier = "positive and finite" if positive else "finite"
        raise VerticalSliceContractError(f"{name} must be {qualifier}")
    return number


def _require_exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise VerticalSliceContractError(f"{name} must equal {expected!r}")


def _load_scenarios(
    raw: object,
    *,
    fd: TriangularFundamentalDiagram,
    domain_length: float,
    final_time: float,
) -> tuple[MovingShockScenario, ...]:
    if not isinstance(raw, list) or not raw:
        raise VerticalSliceContractError("scenarios must be a non-empty array")
    scenarios: list[MovingShockScenario] = []
    seen_ids: set[str] = set()
    seen_seeds: set[int] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise VerticalSliceContractError(f"scenarios[{index}] must be an object")
        scenario_id = item.get("scenario_id")
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise VerticalSliceContractError(f"scenarios[{index}].scenario_id is invalid")
        if scenario_id in seen_ids:
            raise VerticalSliceContractError(f"duplicate scenario_id {scenario_id!r}")
        seed = _positive_int(item.get("seed"), name=f"scenarios[{index}].seed")
        if seed in seen_seeds:
            raise VerticalSliceContractError(f"duplicate scenario seed {seed}")
        left = _finite_float(
            item.get("left_density"), name=f"scenarios[{index}].left_density"
        )
        right = _finite_float(
            item.get("right_density"), name=f"scenarios[{index}].right_density"
        )
        discontinuity = _finite_float(
            item.get("discontinuity"), name=f"scenarios[{index}].discontinuity"
        )
        if not 0.0 <= left < fd.critical_density < right <= fd.jam_density:
            raise VerticalSliceContractError(
                f"{scenario_id} must cross the triangular-FD critical density with "
                "0 <= left < critical < right <= jam"
            )
        if not 0.0 < discontinuity < domain_length:
            raise VerticalSliceContractError(f"{scenario_id} discontinuity is outside the road")
        scenario = MovingShockScenario(scenario_id, left, right, discontinuity, seed)
        problem = scenario.problem(fd)
        if problem.wave_type != "shock":
            raise VerticalSliceContractError(f"{scenario_id} is not a moving shock")
        final_position = problem.shock_position(final_time)
        if not 0.0 < final_position < domain_length:
            raise VerticalSliceContractError(
                f"{scenario_id} shock leaves the road before final_time"
            )
        if math.isclose(problem.shock_speed, 0.0, rel_tol=0.0, abs_tol=1e-12):
            raise VerticalSliceContractError(f"{scenario_id} shock is stationary")
        scenarios.append(scenario)
        seen_ids.add(scenario_id)
        seen_seeds.add(seed)
    return tuple(scenarios)


def load_fixed_vertical_slice(path: str | Path) -> FixedVerticalSlice:
    """Read and fully validate the result-before-training JSON contract."""

    source = Path(path)
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VerticalSliceContractError(f"cannot read vertical-slice config: {exc}") from exc
    if not isinstance(document, dict):
        raise VerticalSliceContractError("vertical-slice config must be a JSON object")

    _require_exact(document.get("schema_version"), SCHEMA_VERSION, name="schema_version")
    _require_exact(document.get("status"), "FIXED_BEFORE_FIRST_TRAINING", name="status")
    _require_exact(document.get("scope"), EXPERIMENT_SCOPE, name="scope")

    runtime = _mapping(document, "runtime_requirements")
    _require_exact(runtime.get("platform"), "Linux", name="runtime_requirements.platform")
    _require_exact(
        _mapping(runtime, "prelaunch_environment"),
        REQUIRED_PRELAUNCH_ENVIRONMENT,
        name="runtime_requirements.prelaunch_environment",
    )

    problem = _mapping(document, "problem")
    _require_exact(problem.get("equation"), "rho_t + f(rho)_x = 0", name="problem.equation")
    _require_exact(
        problem.get("boundary_condition"),
        "FIXED_EXACT_RIEMANN_TRACES_WITH_GODUNOV_REFERENCE_FLUX",
        name="problem.boundary_condition",
    )
    fd_raw = _mapping(problem, "fundamental_diagram")
    fd = TriangularFundamentalDiagram(
        free_flow_speed=_finite_float(
            fd_raw.get("free_flow_speed"),
            name="problem.fundamental_diagram.free_flow_speed",
            positive=True,
        ),
        congestion_wave_speed=_finite_float(
            fd_raw.get("congestion_wave_speed"),
            name="problem.fundamental_diagram.congestion_wave_speed",
            positive=True,
        ),
        jam_density=_finite_float(
            fd_raw.get("jam_density"),
            name="problem.fundamental_diagram.jam_density",
            positive=True,
        ),
    )
    domain_length = _finite_float(
        problem.get("domain_length"), name="problem.domain_length", positive=True
    )
    final_time = _finite_float(
        problem.get("final_time"), name="problem.final_time", positive=True
    )

    methods = document.get("methods")
    if not isinstance(methods, list):
        raise VerticalSliceContractError("methods must be an array")
    method_ids = tuple(item.get("method_id") for item in methods if isinstance(item, dict))
    _require_exact(method_ids, METHOD_IDS, name="ordered method ids")
    _require_exact(
        methods[0].get("physics_loss"),
        "POINTWISE_AUTODIFF_LWR_RESIDUAL",
        name="STANDARD_STRONG_FORM_PINN.physics_loss",
    )
    _require_exact(
        methods[1].get("physics_loss"),
        "RECTANGULAR_CONTROL_VOLUME_BALANCE_PLUS_EXACT_DISCRETE_KRUZKOV_SUPREMUM",
        name="WEAK_CV_ENTROPY_CANDIDATE.physics_loss",
    )

    model = _mapping(document, "shared_model")
    _positive_int(model.get("hidden_width"), name="shared_model.hidden_width")
    _positive_int(model.get("hidden_layers"), name="shared_model.hidden_layers")
    _require_exact(model.get("activation"), "TANH", name="shared_model.activation")
    _require_exact(
        model.get("output_transform"),
        "JAM_DENSITY_TIMES_SIGMOID",
        name="shared_model.output_transform",
    )
    _require_exact(
        model.get("initialization"),
        "XAVIER_UNIFORM_ZERO_BIAS",
        name="shared_model.initialization",
    )

    optimization = _mapping(document, "shared_optimization")
    _require_exact(optimization.get("optimizer"), "ADAM", name="shared_optimization.optimizer")
    _positive_int(
        optimization.get("optimizer_steps"), name="shared_optimization.optimizer_steps"
    )
    _finite_float(
        optimization.get("learning_rate"),
        name="shared_optimization.learning_rate",
        positive=True,
    )
    _require_exact(
        optimization.get("early_stopping"), False, name="shared_optimization.early_stopping"
    )
    _require_exact(
        optimization.get("mixed_precision"), False, name="shared_optimization.mixed_precision"
    )
    _require_exact(optimization.get("dtype"), "FLOAT64", name="shared_optimization.dtype")

    sampling = _mapping(document, "shared_sampling")
    _require_exact(
        sampling.get("fixed_for_all_optimizer_steps"),
        True,
        name="shared_sampling.fixed_for_all_optimizer_steps",
    )
    strong_points = _positive_int(
        sampling.get("strong_form_interior_points"),
        name="shared_sampling.strong_form_interior_points",
    )
    weak_volumes = _positive_int(
        sampling.get("weak_control_volumes"),
        name="shared_sampling.weak_control_volumes",
    )
    face_order = _positive_int(
        sampling.get("weak_face_quadrature_order"),
        name="shared_sampling.weak_face_quadrature_order",
    )
    _positive_int(
        sampling.get("initial_condition_cells"),
        name="shared_sampling.initial_condition_cells",
    )
    _positive_int(
        sampling.get("initial_condition_quadrature_order"),
        name="shared_sampling.initial_condition_quadrature_order",
    )
    _positive_int(
        sampling.get("boundary_time_points_per_side"),
        name="shared_sampling.boundary_time_points_per_side",
    )
    space_half_width = _finite_float(
        sampling.get("weak_space_half_width"),
        name="shared_sampling.weak_space_half_width",
        positive=True,
    )
    time_half_width = _finite_float(
        sampling.get("weak_time_half_width"),
        name="shared_sampling.weak_time_half_width",
        positive=True,
    )
    if 2.0 * space_half_width >= domain_length:
        raise VerticalSliceContractError("weak control-volume width spans the road")
    if 2.0 * time_half_width >= final_time:
        raise VerticalSliceContractError("weak control-volume height spans the time domain")
    _require_exact(
        sampling.get("equal_physics_network_evaluations_per_step"),
        True,
        name="shared_sampling.equal_physics_network_evaluations_per_step",
    )
    weak_face_evaluations = weak_volumes * 4 * face_order
    if strong_points != weak_face_evaluations:
        raise VerticalSliceContractError(
            "strong and weak physics losses must use equal network point evaluations per step"
        )

    loss_weights = _mapping(document, "loss_weights")
    for key in ("initial_condition", "boundary_trace", "physics", "entropy"):
        _finite_float(loss_weights.get(key), name=f"loss_weights.{key}", positive=True)

    strong_definition = _mapping(document, "strong_form_definition")
    _require_exact(
        strong_definition.get("residual"),
        "AUTODIFF_RHO_T_PLUS_PIECEWISE_TRIANGULAR_FLUX_SLOPE_TIMES_RHO_X",
        name="strong_form_definition.residual",
    )
    _require_exact(
        strong_definition.get("normalization"),
        "JAM_DENSITY_OVER_FINAL_TIME_PLUS_CAPACITY_OVER_LENGTH",
        name="strong_form_definition.normalization",
    )

    entropy = _mapping(document, "weak_entropy_definition")
    _require_exact(
        entropy.get("entropy_family"),
        "KRUZKOV_ABSOLUTE_VALUE",
        name="weak_entropy_definition.entropy_family",
    )
    _require_exact(
        entropy.get("k_supremum_breakpoints"),
        "ZERO_CRITICAL_JAM_AND_STOP_GRADIENT_FACE_DENSITIES",
        name="weak_entropy_definition.k_supremum_breakpoints",
    )
    _require_exact(
        entropy.get("entropy_flux"),
        "G(max(a,k),max(b,k))-G(min(a,k),min(b,k))",
        name="weak_entropy_definition.entropy_flux",
    )
    _require_exact(
        entropy.get("positive_defect_penalty"),
        "MEAN_SQUARED_RELU_OF_CELLWISE_SUPREMUM",
        name="weak_entropy_definition.positive_defect_penalty",
    )
    _require_exact(
        entropy.get("normalization"),
        "JAM_DENSITY_TIMES_CONTROL_VOLUME_WIDTH",
        name="weak_entropy_definition.normalization",
    )

    reference = _mapping(document, "reference")
    _require_exact(
        reference.get("analytical_solution"),
        "RANKINE_HUGONIOT_MOVING_SHOCK_CELL_AVERAGES",
        name="reference.analytical_solution",
    )
    _require_exact(
        reference.get("finite_volume_solver"),
        "GODUNOV_CTM",
        name="reference.finite_volume_solver",
    )
    godunov_cells = _positive_int(reference.get("godunov_cells"), name="reference.godunov_cells")
    godunov_cfl = _finite_float(
        reference.get("godunov_cfl"), name="reference.godunov_cfl", positive=True
    )
    if godunov_cfl > 1.0:
        raise VerticalSliceContractError("reference.godunov_cfl must not exceed one")

    evaluation = _mapping(document, "evaluation")
    raw_times = evaluation.get("times")
    if not isinstance(raw_times, list) or not raw_times:
        raise VerticalSliceContractError("evaluation.times must be a non-empty array")
    times = tuple(
        _finite_float(value, name=f"evaluation.times[{index}]", positive=True)
        for index, value in enumerate(raw_times)
    )
    if tuple(sorted(set(times))) != times or not math.isclose(times[-1], final_time):
        raise VerticalSliceContractError(
            "evaluation.times must be strictly increasing and end at final_time"
        )
    reference_dt = godunov_cfl * (domain_length / godunov_cells) / fd.maximum_wave_speed
    for value in times:
        steps = value / reference_dt
        if not math.isclose(steps, round(steps), rel_tol=0.0, abs_tol=1e-10):
            raise VerticalSliceContractError(
                "every evaluation time must be an integer multiple of the Godunov time step"
            )
    for key in (
        "spatial_cells",
        "cell_average_quadrature_order",
        "boundary_time_quadrature_order",
        "entropy_control_volume_x_cells",
        "entropy_control_volume_t_cells",
        "entropy_face_quadrature_order",
    ):
        _positive_int(evaluation.get(key), name=f"evaluation.{key}")
    _finite_float(
        evaluation.get("entropy_violation_tolerance"),
        name="evaluation.entropy_violation_tolerance",
        positive=True,
    )
    _require_exact(
        evaluation.get("shock_position_definition"),
        "UNIQUE_INCREASING_MID_DENSITY_CROSSING",
        name="evaluation.shock_position_definition",
    )
    shock_fraction = _finite_float(
        evaluation.get("shock_minimum_resolved_jump_fraction"),
        name="evaluation.shock_minimum_resolved_jump_fraction",
        positive=True,
    )
    if shock_fraction > 1.0:
        raise VerticalSliceContractError(
            "evaluation.shock_minimum_resolved_jump_fraction must not exceed one"
        )

    cost = _mapping(document, "cost_accounting")
    for key in (
        "record_optimizer_steps",
        "record_backward_passes",
        "record_network_point_evaluations",
        "record_parameter_count",
        "record_wall_seconds",
        "record_peak_accelerator_memory_bytes",
    ):
        _require_exact(cost.get(key), True, name=f"cost_accounting.{key}")

    output = _mapping(document, "output_policy")
    _require_exact(
        tuple(output.get("allowed_files", ())),
        ALLOWED_OUTPUT_FILES,
        name="allowed outputs",
    )
    _require_exact(output.get("save_checkpoints"), False, name="output_policy.save_checkpoints")
    _require_exact(
        output.get("save_field_trajectories"),
        False,
        name="output_policy.save_field_trajectories",
    )
    _require_exact(
        output.get("save_training_history"),
        False,
        name="output_policy.save_training_history",
    )
    claims = _mapping(document, "claim_boundary")
    _require_exact(
        claims.get("highest_permitted_result_status"),
        HIGHEST_RESULT_STATUS,
        name="claim_boundary.highest_permitted_result_status",
    )
    _require_exact(
        claims.get("gp1_decision_authorized"),
        False,
        name="claim_boundary.gp1_decision_authorized",
    )
    _require_exact(
        claims.get("fifteen_percent_threshold_applies"),
        False,
        name="claim_boundary.fifteen_percent_threshold_applies",
    )
    _require_exact(
        claims.get("publication_claim_authorized"),
        False,
        name="claim_boundary.publication_claim_authorized",
    )

    scenarios = _load_scenarios(
        document.get("scenarios"),
        fd=fd,
        domain_length=domain_length,
        final_time=final_time,
    )
    return FixedVerticalSlice(document, fd, domain_length, final_time, scenarios)


def training_point_evaluation_budget(spec: FixedVerticalSlice) -> dict[str, int]:
    """Return exact planned network evaluations; this is not a wall-time proxy."""

    sampling = spec.document["shared_sampling"]
    steps = int(spec.document["shared_optimization"]["optimizer_steps"])
    initial = int(sampling["initial_condition_cells"]) * int(
        sampling["initial_condition_quadrature_order"]
    )
    boundary = 2 * int(sampling["boundary_time_points_per_side"])
    strong_physics = int(sampling["strong_form_interior_points"])
    weak_physics = (
        int(sampling["weak_control_volumes"])
        * 4
        * int(sampling["weak_face_quadrature_order"])
    )
    if strong_physics != weak_physics:
        raise VerticalSliceContractError("physics network-evaluation budgets diverge")
    per_step = initial + boundary + strong_physics
    return {
        "initial_condition_per_step": initial,
        "boundary_per_step": boundary,
        "physics_per_step_per_method": strong_physics,
        "total_per_step_per_method": per_step,
        "optimizer_steps_per_method_scenario": steps,
        "total_per_method_scenario": steps * per_step,
        "total_all_scenarios_and_methods": steps
        * per_step
        * len(spec.scenarios)
        * len(METHOD_IDS),
    }


def build_execution_plan(
    spec: FixedVerticalSlice, *, source_revision: str, device: str
) -> dict[str, Any]:
    """Build the compact plan recorded before importing PyTorch."""

    if not isinstance(source_revision, str) or not source_revision.strip():
        raise VerticalSliceContractError("source_revision must be non-empty")
    if not isinstance(device, str) or not device.strip():
        raise VerticalSliceContractError("device must be non-empty")
    return {
        "experiment_id": spec.document["experiment_id"],
        "scope": EXPERIMENT_SCOPE,
        "source_revision": source_revision,
        "device": device,
        "highest_permitted_result_status": HIGHEST_RESULT_STATUS,
        "method_ids": list(METHOD_IDS),
        "scenario_ids": [item.scenario_id for item in spec.scenarios],
        "scenario_count": len(spec.scenarios),
        "paired_method_run_count": len(spec.scenarios) * len(METHOD_IDS),
        "training_point_evaluation_budget": training_point_evaluation_budget(spec),
        "shock_position_metric": {
            "definition": spec.document["evaluation"]["shock_position_definition"],
            "minimum_resolved_jump_fraction": spec.document["evaluation"][
                "shock_minimum_resolved_jump_fraction"
            ],
        },
        "gp1_decision_authorized": False,
        "fifteen_percent_threshold_applies": False,
    }


def triangular_flux_numpy(
    density: ArrayLike, fd: TriangularFundamentalDiagram
) -> NDArray[np.float64]:
    """Evaluate the triangular flux without silently clipping density."""

    rho = np.asarray(density, dtype=np.float64)
    return np.minimum(
        fd.free_flow_speed * rho,
        fd.congestion_wave_speed * (fd.jam_density - rho),
    )


def godunov_flux_numpy(
    left_density: ArrayLike,
    right_density: ArrayLike,
    fd: TriangularFundamentalDiagram,
) -> NDArray[np.float64]:
    """Demand-supply Godunov flux, vectorized over broadcast-compatible arrays."""

    left = np.asarray(left_density, dtype=np.float64)
    right = np.asarray(right_density, dtype=np.float64)
    demand = np.minimum(fd.free_flow_speed * left, fd.capacity)
    supply = np.minimum(fd.capacity, fd.congestion_wave_speed * (fd.jam_density - right))
    return np.minimum(demand, supply)


def gauss_legendre_unit(order: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Nodes and weights on [-1, 1] with validated positive order."""

    order = _positive_int(order, name="quadrature order")
    nodes, weights = np.polynomial.legendre.leggauss(order)
    return np.asarray(nodes, dtype=np.float64), np.asarray(weights, dtype=np.float64)


def control_volume_mass_residuals_from_faces(
    *,
    rho_bottom: ArrayLike,
    rho_top: ArrayLike,
    rho_left: ArrayLike,
    rho_right: ArrayLike,
    quadrature_weights: ArrayLike,
    widths: ArrayLike,
    heights: ArrayLike,
    fd: TriangularFundamentalDiagram,
) -> NDArray[np.float64]:
    """Integrated mass residual for rectangular control-volume face samples."""

    bottom = np.asarray(rho_bottom, dtype=np.float64)
    top = np.asarray(rho_top, dtype=np.float64)
    left = np.asarray(rho_left, dtype=np.float64)
    right = np.asarray(rho_right, dtype=np.float64)
    if bottom.ndim != 2 or not (bottom.shape == top.shape == left.shape == right.shape):
        raise VerticalSliceContractError("control-volume face arrays must share shape (volume, q)")
    weights = np.asarray(quadrature_weights, dtype=np.float64)
    if weights.shape != (bottom.shape[1],):
        raise VerticalSliceContractError("quadrature weights do not match face samples")
    widths_array = np.broadcast_to(np.asarray(widths, dtype=np.float64), (bottom.shape[0],))
    heights_array = np.broadcast_to(np.asarray(heights, dtype=np.float64), (bottom.shape[0],))
    temporal = 0.5 * widths_array * np.sum(weights * (top - bottom), axis=1)
    spatial = 0.5 * heights_array * np.sum(
        weights * (triangular_flux_numpy(right, fd) - triangular_flux_numpy(left, fd)),
        axis=1,
    )
    return np.asarray(temporal + spatial, dtype=np.float64)


def kruzkov_entropy_supremum_from_faces(
    *,
    rho_bottom: ArrayLike,
    rho_top: ArrayLike,
    rho_left: ArrayLike,
    rho_right: ArrayLike,
    quadrature_weights: ArrayLike,
    widths: ArrayLike,
    heights: ArrayLike,
    fd: TriangularFundamentalDiagram,
) -> NDArray[np.float64]:
    """Exact discrete supremum of integrated Kružkov entropy defect.

    For the piecewise-linear triangular flux and fixed face quadrature, the
    defect is piecewise affine in ``k``.  Its supremum on [0, rho_j] is attained
    at zero, critical density, jam density, or one of the sampled face values.
    """

    bottom = np.asarray(rho_bottom, dtype=np.float64)
    top = np.asarray(rho_top, dtype=np.float64)
    left = np.asarray(rho_left, dtype=np.float64)
    right = np.asarray(rho_right, dtype=np.float64)
    if bottom.ndim != 2 or not (bottom.shape == top.shape == left.shape == right.shape):
        raise VerticalSliceContractError("control-volume face arrays must share shape (volume, q)")
    weights = np.asarray(quadrature_weights, dtype=np.float64)
    if weights.shape != (bottom.shape[1],):
        raise VerticalSliceContractError("quadrature weights do not match face samples")
    widths_array = np.broadcast_to(np.asarray(widths, dtype=np.float64), (bottom.shape[0],))
    heights_array = np.broadcast_to(np.asarray(heights, dtype=np.float64), (bottom.shape[0],))
    fixed = np.broadcast_to(
        np.array([0.0, fd.critical_density, fd.jam_density], dtype=np.float64),
        (bottom.shape[0], 3),
    )
    breakpoints = np.concatenate((fixed, bottom, top, left, right), axis=1)
    k = np.clip(breakpoints, 0.0, fd.jam_density)[:, :, None]

    bottom_k = bottom[:, None, :]
    top_k = top[:, None, :]
    left_k = left[:, None, :]
    right_k = right[:, None, :]
    eta_delta = np.abs(top_k - k) - np.abs(bottom_k - k)

    def entropy_flux(trace: NDArray[np.float64]) -> NDArray[np.float64]:
        upper = np.maximum(trace, k)
        lower = np.minimum(trace, k)
        return triangular_flux_numpy(upper, fd) - triangular_flux_numpy(lower, fd)

    flux_delta = entropy_flux(right_k) - entropy_flux(left_k)
    temporal = 0.5 * widths_array[:, None] * np.sum(weights * eta_delta, axis=2)
    spatial = 0.5 * heights_array[:, None] * np.sum(weights * flux_delta, axis=2)
    return np.asarray(np.max(temporal + spatial, axis=1), dtype=np.float64)


def shock_position_from_cell_averages(
    cell_averages: ArrayLike,
    cell_edges: ArrayLike,
    *,
    left_density: float,
    right_density: float,
    minimum_resolved_jump_fraction: float,
) -> float | None:
    """Locate one resolved increasing mid-density crossing.

    A location is unavailable when the sampled field does not cover the fixed
    central fraction of the Riemann-state contrast or crosses the midpoint more
    than once. This prevents a tiny oscillation from being labelled a shock.
    """

    values = np.asarray(cell_averages, dtype=np.float64)
    edges = np.asarray(cell_edges, dtype=np.float64)
    if values.ndim != 1 or edges.shape != (values.size + 1,) or values.size < 2:
        raise VerticalSliceContractError("cell averages and edges have incompatible shapes")
    if not np.all(np.isfinite(values)) or not np.all(np.isfinite(edges)):
        raise VerticalSliceContractError("cell averages and edges must be finite")
    left = _finite_float(left_density, name="left_density")
    right = _finite_float(right_density, name="right_density")
    fraction = _finite_float(
        minimum_resolved_jump_fraction,
        name="minimum_resolved_jump_fraction",
        positive=True,
    )
    if right <= left or fraction > 1.0:
        raise VerticalSliceContractError(
            "shock states and minimum resolved jump fraction are inconsistent"
        )

    contrast = right - left
    midpoint = 0.5 * (left + right)
    half_required_span = 0.5 * fraction * contrast
    if (
        float(np.min(values)) > midpoint - half_required_span
        or float(np.max(values)) < midpoint + half_required_span
    ):
        return None

    above = values >= midpoint
    if bool(above[0]) or not bool(above[-1]):
        return None
    crossings = np.flatnonzero((~above[:-1]) & above[1:])
    if crossings.size != 1:
        return None
    index = int(crossings[0])
    centers = 0.5 * (edges[:-1] + edges[1:])
    lower_value = float(values[index])
    upper_value = float(values[index + 1])
    if upper_value <= lower_value:
        return None
    weight = (midpoint - lower_value) / (upper_value - lower_value)
    return float(centers[index] + weight * (centers[index + 1] - centers[index]))
