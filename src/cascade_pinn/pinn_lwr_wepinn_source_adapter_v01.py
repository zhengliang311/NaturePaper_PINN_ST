"""Contract loader for the source-faithful homogeneous-LWR WE-PINN adapter.

This module performs no optimization and imports no training framework.  It
checks the fixed development cohort and the small set of upstream choices that
must remain unchanged before server-side implementation or training begins.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any


class SourceAdapterContractError(ValueError):
    """Raised when the pre-training adapter contract is internally inconsistent."""


@dataclass(frozen=True)
class AdapterScenario:
    scenario_id: str
    family: str
    left_density: float
    right_density: float
    discontinuity: float
    seed: int


FIXED_UPSTREAM_COMMIT = "f68c6f3a13465cd29e0b045e61e178e01ae62ec8"
FIXED_DEVELOPMENT_SCENARIOS = (
    AdapterScenario("LWR-SF-A01", "MOVING_SHOCK", 0.08, 0.64, 0.35, 26200101),
    AdapterScenario("LWR-SF-A02", "MOVING_SHOCK", 0.22, 0.78, 0.61, 26200102),
    AdapterScenario("LWR-SF-A03", "STATIONARY_SHOCK", 0.10, 0.80, 0.41, 26200103),
    AdapterScenario("LWR-SF-A04", "STATIONARY_SHOCK", 0.24, 0.52, 0.67, 26200104),
    AdapterScenario("LWR-SF-A05", "RAREFACTION", 0.72, 0.12, 0.38, 26200105),
    AdapterScenario("LWR-SF-A06", "RAREFACTION", 0.60, 0.20, 0.58, 26200106),
)


@dataclass(frozen=True)
class SourceAdapterContract:
    document: dict[str, Any]
    scenarios: tuple[AdapterScenario, ...]
    free_flow_speed: float
    congestion_wave_speed: float
    jam_density: float
    final_time: float

    @property
    def critical_density(self) -> float:
        return (
            self.congestion_wave_speed
            * self.jam_density
            / (self.free_flow_speed + self.congestion_wave_speed)
        )

    def flux(self, density: float) -> float:
        return min(
            self.free_flow_speed * density,
            self.congestion_wave_speed * (self.jam_density - density),
        )

    def shock_speed(self, scenario: AdapterScenario) -> float:
        return (self.flux(scenario.right_density) - self.flux(scenario.left_density)) / (
            scenario.right_density - scenario.left_density
        )


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise SourceAdapterContractError(f"{key} must be an object")
    return value


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SourceAdapterContractError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0.0):
        raise SourceAdapterContractError(f"{name} must be finite" + (" and positive" if positive else ""))
    return result


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise SourceAdapterContractError(f"{name} must equal {expected!r}")


def _load_scenarios(document: dict[str, Any]) -> tuple[AdapterScenario, ...]:
    rows = document.get("development_scenarios")
    if not isinstance(rows, list):
        raise SourceAdapterContractError("development_scenarios must be an array")
    scenarios: list[AdapterScenario] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SourceAdapterContractError(f"development_scenarios[{index}] must be an object")
        scenario_id = row.get("scenario_id")
        family = row.get("family")
        seed = row.get("seed")
        if not isinstance(scenario_id, str) or not scenario_id:
            raise SourceAdapterContractError(f"development_scenarios[{index}].scenario_id is invalid")
        if family not in {"MOVING_SHOCK", "STATIONARY_SHOCK", "RAREFACTION"}:
            raise SourceAdapterContractError(f"unsupported family for {scenario_id}")
        if isinstance(seed, bool) or not isinstance(seed, int) or seed <= 0:
            raise SourceAdapterContractError(f"seed is invalid for {scenario_id}")
        scenarios.append(
            AdapterScenario(
                scenario_id=scenario_id,
                family=family,
                left_density=_finite(row.get("left_density"), name=f"{scenario_id}.left_density"),
                right_density=_finite(row.get("right_density"), name=f"{scenario_id}.right_density"),
                discontinuity=_finite(row.get("discontinuity"), name=f"{scenario_id}.discontinuity"),
                seed=seed,
            )
        )
    return tuple(scenarios)


def load_source_adapter_contract(path: str | Path) -> SourceAdapterContract:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise SourceAdapterContractError("contract root must be an object")
    _exact(document.get("schema_version"), "PINN-LWR-WEPINN-SOURCE-ADAPTER-v0.1", name="schema_version")
    _exact(document.get("status"), "FIXED_BEFORE_FIRST_TRAINING", name="status")
    _exact(
        document.get("scope"),
        "HOMOGENEOUS_TRIANGULAR_LWR_SOURCE_ADAPTER_DEVELOPMENT_ONLY",
        name="scope",
    )

    upstream = _mapping(document, "upstream")
    _exact(upstream.get("repository"), "https://github.com/oubarka-ismail/WE-PINNs", name="upstream.repository")
    commit = upstream.get("commit")
    _exact(commit, FIXED_UPSTREAM_COMMIT, name="upstream.commit")
    _exact(upstream.get("license"), "MIT", name="upstream.license")
    _exact(upstream.get("native_triangular_lwr_support"), False, name="upstream.native_triangular_lwr_support")

    problem = _mapping(document, "problem")
    _exact(problem.get("equation"), "rho_t + f(rho)_x = 0", name="problem.equation")
    _exact(problem.get("flux"), "min(v*rho, w*(rho_j-rho))", name="problem.flux")
    _exact(
        problem.get("boundary_condition"),
        "ZERO_NORMAL_DERIVATIVE_WITH_WAVES_REMAINING_INTERIOR",
        name="problem.boundary_condition",
    )
    _exact(
        problem.get("stage_a_discontinuous_flux_interfaces_allowed"),
        False,
        name="problem.stage_a_discontinuous_flux_interfaces_allowed",
    )
    domain = _mapping(problem, "domain")
    x_min = _finite(domain.get("x_min"), name="domain.x_min")
    x_max = _finite(domain.get("x_max"), name="domain.x_max")
    t_min = _finite(domain.get("t_min"), name="domain.t_min")
    t_max = _finite(domain.get("t_max"), name="domain.t_max", positive=True)
    if (x_min, x_max, t_min, t_max) != (0.0, 1.0, 0.0, 0.24):
        raise SourceAdapterContractError("stage-A domain must be exactly [0,1] x [0,0.24]")
    fd = _mapping(problem, "fundamental_diagram")
    free = _finite(fd.get("free_flow_speed"), name="free_flow_speed", positive=True)
    congestion = _finite(fd.get("congestion_wave_speed"), name="congestion_wave_speed", positive=True)
    jam = _finite(fd.get("jam_density"), name="jam_density", positive=True)
    _exact(free, 1.0, name="free_flow_speed")
    _exact(congestion, 0.5, name="congestion_wave_speed")
    _exact(jam, 1.0, name="jam_density")

    profile = _mapping(document, "preserved_upstream_profile")
    _exact(
        profile.get("profile_name"),
        "OFFICIAL_SCALAR_QUICK_COMMAND_WITHOUT_LBFGS",
        name="preserved_upstream_profile.profile_name",
    )
    network = _mapping(profile, "network")
    expected_network = {
        "hidden_layers": 5,
        "hidden_width": 50,
        "activation": "SCALED_TANH_0.8",
        "experts": 1,
        "we_hard_initial_condition": True,
    }
    for key, expected in expected_network.items():
        _exact(network.get(key), expected, name=f"network.{key}")
    volumes = _mapping(profile, "control_volumes")
    for key, expected in {
        "space_count": 50,
        "time_count": 50,
        "placement": "HALTON_STYLE_FIXED_QUASI_RANDOM",
        "overlap_factor": 2.5,
        "gauss_legendre_face_order": 12,
    }.items():
        _exact(volumes.get(key), expected, name=f"control_volumes.{key}")
    entropy = _mapping(profile, "entropy")
    _exact(entropy.get("family"), "KRUZKOV_ABSOLUTE_VALUE", name="entropy.family")
    _exact(entropy.get("k_count"), 50, name="entropy.k_count")
    _exact(
        entropy.get("aggregation"),
        "MEAN_OF_CELLWISE_MEAN_SQUARED_POSITIVE_DEFECTS",
        name="entropy.aggregation",
    )
    sampling = _mapping(profile, "sampling_and_validation")
    for key, expected in {
        "boundary_interval_count": 80,
        "we_soft_initial_points": 1000,
        "standard_initial_points_per_step": 100,
        "standard_interior_points_per_step": 2500,
        "standard_resamples_each_step": True,
        "we_validation_grid": "STRUCTURED_50_BY_50",
        "standard_validation_points_fixed_before_training": True,
    }.items():
        _exact(sampling.get(key), expected, name=f"sampling_and_validation.{key}")
    optimization = _mapping(profile, "optimization")
    for key, expected in {
        "optimizer": "ADAM",
        "adam_steps": 2000,
        "learning_rate": 0.005,
        "cosine_eta_min": 0.0001,
        "gradient_clip_norm": 1.0,
        "lbfgs_enabled": False,
        "early_stopping": True,
        "early_stopping_patience": 8,
        "validation_every_steps": 200,
        "entropy_warmup_steps": 0,
        "tensor_dtype": "FLOAT32",
        "running_normalizer_momentum": 0.99,
        "dual_update_frequency": 100,
        "boundary_loss_multiplier": 100.0,
    }.items():
        _exact(optimization.get(key), expected, name=f"optimization.{key}")
    finite_volume = _mapping(profile, "finite_volume_reference")
    _exact(finite_volume.get("space_cells"), 800, name="finite_volume_reference.space_cells")
    _exact(finite_volume.get("cfl"), 0.9, name="finite_volume_reference.cfl")

    adaptations = _mapping(document, "traffic_specific_adaptations")
    _exact(
        adaptations.get("replace_scalar_flux_only"),
        True,
        name="traffic_specific_adaptations.replace_scalar_flux_only",
    )
    _exact(
        adaptations.get("density_output"),
        "SIGMOID_EXPERT_THEN_CLAMP_TO_ZERO_ONE",
        name="traffic_specific_adaptations.density_output",
    )
    _exact(
        adaptations.get("entropy_flux"),
        "sign(rho-k)*(f(rho)-f(k))",
        name="traffic_specific_adaptations.entropy_flux",
    )
    _exact(
        adaptations.get("reference_solution"),
        "ANALYTICAL_TRIANGULAR_LWR_RIEMANN_PLUS_GODUNOV_FV",
        name="traffic_specific_adaptations.reference_solution",
    )

    methods = document.get("methods")
    if not isinstance(methods, list):
        raise SourceAdapterContractError("methods must be an array")
    method_ids = [row.get("method_id") for row in methods if isinstance(row, dict)]
    if method_ids != [
        "WE_PINN_LWR_SOURCE_ADAPTER",
        "STANDARD_PINN_LWR_SOURCE_ADAPTER",
        "GODUNOV_FV_REFERENCE",
    ]:
        raise SourceAdapterContractError("method order or membership changed")

    scenarios = _load_scenarios(document)
    cohort = _mapping(document, "cohort_policy")
    _exact(cohort.get("scenario_count"), 6, name="cohort_policy.scenario_count")
    _exact(cohort.get("scenarios_per_family"), 2, name="cohort_policy.scenarios_per_family")
    if len(scenarios) != 6 or len({row.scenario_id for row in scenarios}) != 6:
        raise SourceAdapterContractError("stage-A scenarios must contain six unique IDs")
    excluded = cohort.get("excluded_prior_scenario_ids")
    if not isinstance(excluded, list) or set(excluded) != {f"MS{index:02d}" for index in range(1, 17)}:
        raise SourceAdapterContractError("excluded prior cohort must be exactly MS01--MS16")
    if set(excluded) & {row.scenario_id for row in scenarios}:
        raise SourceAdapterContractError("development cohort overlaps the prior moving-shock cohort")

    contract = SourceAdapterContract(document, scenarios, free, congestion, jam, t_max)
    family_counts = {family: 0 for family in ("MOVING_SHOCK", "STATIONARY_SHOCK", "RAREFACTION")}
    for row in scenarios:
        if not (0.0 < row.left_density < jam and 0.0 < row.right_density < jam):
            raise SourceAdapterContractError(f"{row.scenario_id} density is outside the invariant domain")
        if not (x_min < row.discontinuity < x_max):
            raise SourceAdapterContractError(f"{row.scenario_id} discontinuity is outside the road")
        family_counts[row.family] += 1
        if row.family in {"MOVING_SHOCK", "STATIONARY_SHOCK"}:
            if not row.left_density < row.right_density:
                raise SourceAdapterContractError(f"{row.scenario_id} is not a shock for concave LWR flux")
            if not row.left_density < contract.critical_density < row.right_density:
                raise SourceAdapterContractError(
                    f"{row.scenario_id} is not a cross-critical triangular-LWR shock"
                )
            speed = contract.shock_speed(row)
            if row.family == "MOVING_SHOCK" and abs(speed) <= 1e-6:
                raise SourceAdapterContractError(f"{row.scenario_id} is not moving")
            if row.family == "STATIONARY_SHOCK" and abs(speed) > 1e-12:
                raise SourceAdapterContractError(f"{row.scenario_id} is not stationary")
            terminal = row.discontinuity + speed * contract.final_time
            if not x_min < terminal < x_max:
                raise SourceAdapterContractError(f"{row.scenario_id} shock exits the road")
        else:
            if not row.left_density > contract.critical_density > row.right_density:
                raise SourceAdapterContractError(f"{row.scenario_id} rarefaction must span critical density")
            if not (
                x_min < row.discontinuity - congestion * contract.final_time
                and row.discontinuity + free * contract.final_time < x_max
            ):
                raise SourceAdapterContractError(f"{row.scenario_id} rarefaction reaches a boundary")
    if family_counts != {"MOVING_SHOCK": 2, "STATIONARY_SHOCK": 2, "RAREFACTION": 2}:
        raise SourceAdapterContractError("each stage-A family must contain exactly two scenarios")
    if scenarios != FIXED_DEVELOPMENT_SCENARIOS:
        raise SourceAdapterContractError("the fixed six-record development cohort changed")

    execution = _mapping(document, "execution")
    _exact(execution.get("server_only"), True, name="execution.server_only")
    _exact(
        execution.get("paired_candidate_and_comparator_same_device"),
        True,
        name="execution.paired_candidate_and_comparator_same_device",
    )
    _exact(execution.get("preflight_optimizer_steps_per_neural_method"), 1, name="execution.preflight_optimizer_steps_per_neural_method")
    _exact(execution.get("development_optimizer_steps_per_neural_method"), 2000, name="execution.development_optimizer_steps_per_neural_method")
    _exact(
        execution.get("run_order"),
        [
            "SOURCE_PARITY_PREFLIGHT",
            "LWR-SF-A01",
            "LWR-SF-A02",
            "LWR-SF-A03",
            "LWR-SF-A04",
            "LWR-SF-A05",
            "LWR-SF-A06",
        ],
        name="execution.run_order",
    )
    _exact(execution.get("stop_before_development_if_source_parity_fails"), True, name="execution.stop_before_development_if_source_parity_fails")
    _exact(
        execution.get("allowed_output_files"),
        ["run-summary.json", "run.log"],
        name="execution.allowed_output_files",
    )
    _exact(execution.get("save_checkpoints"), False, name="execution.save_checkpoints")
    _exact(
        execution.get("save_field_trajectories"),
        False,
        name="execution.save_field_trajectories",
    )
    blockers = _mapping(document, "next_stage_blockers")
    if any(blockers.get(key) is not True for key in (
        "fixed_bottleneck_requires_discontinuous_flux_interface_contract",
        "time_varying_bottleneck_requires_discontinuous_flux_interface_contract",
        "incident_interface_requires_entropy_germ_contract",
    )):
        raise SourceAdapterContractError("all discontinuous-flux extensions must remain blocked")
    _exact(blockers.get("gp1_200_scenario_pilot_authorized"), False, name="next_stage_blockers.gp1_200_scenario_pilot_authorized")
    _exact(
        cohort.get("development_results_cannot_populate_future_gp1_confirmation"),
        True,
        name="cohort_policy.development_results_cannot_populate_future_gp1_confirmation",
    )
    claims = _mapping(document, "claim_boundary")
    _exact(
        claims.get("highest_permitted_result_status"),
        "SOURCE_ADAPTER_DEVELOPMENT_COMPLETED",
        name="claim_boundary.highest_permitted_result_status",
    )
    for key in ("gp1_decision_authorized", "city_scale_pinn_authorized", "publication_claim_authorized"):
        _exact(claims.get(key), False, name=f"claim_boundary.{key}")
    return contract


def require_upstream_checkout_head(
    contract: SourceAdapterContract, observed_head: str
) -> None:
    """Require a server checkout to match the source revision fixed by the contract."""

    if not isinstance(observed_head, str):
        raise SourceAdapterContractError("upstream.checkout_head must be a string")
    _exact(
        observed_head.strip(),
        contract.document["upstream"]["commit"],
        name="upstream.checkout_head",
    )


def stage_a_budget(contract: SourceAdapterContract) -> dict[str, int]:
    """Return fixed neural and finite-volume maxima for the stage-A run."""

    profile = contract.document["preserved_upstream_profile"]
    volumes = profile["control_volumes"]
    optimization = profile["optimization"]
    scenario_count = len(contract.scenarios)
    steps = int(optimization["adam_steps"])
    preflight_steps_per_method = int(
        contract.document["execution"]["preflight_optimizer_steps_per_neural_method"]
    )
    finite_volume = profile["finite_volume_reference"]
    fv_space_cells = int(finite_volume["space_cells"])
    fv_cfl = float(finite_volume["cfl"])
    domain = contract.document["problem"]["domain"]
    road_length = float(domain["x_max"]) - float(domain["x_min"])
    maximum_wave_speed = max(contract.free_flow_speed, contract.congestion_wave_speed)
    maximum_fv_steps_per_scenario = math.ceil(
        contract.final_time
        * maximum_wave_speed
        / (fv_cfl * road_length / fv_space_cells)
    )
    control_volume_count = int(volumes["space_count"]) * int(volumes["time_count"])
    face_order = int(volumes["gauss_legendre_face_order"])
    boundary_count = int(profile["sampling_and_validation"]["boundary_interval_count"])
    standard_initial_count = int(
        profile["sampling_and_validation"]["standard_initial_points_per_step"]
    )
    weak_face_points_per_step = (
        control_volume_count * 4 * face_order
    )
    strong_interior_points_per_step = control_volume_count
    boundary_points_per_step = 2 * boundary_count * face_order
    weak_points_per_step = weak_face_points_per_step + boundary_points_per_step
    strong_points_per_step = (
        strong_interior_points_per_step
        + standard_initial_count
        + boundary_points_per_step
    )
    validation_calls_per_scenario = 1 + steps // int(
        optimization["validation_every_steps"]
    )
    weak_training = scenario_count * steps * weak_points_per_step
    strong_training = scenario_count * steps * strong_points_per_step
    weak_validation = scenario_count * validation_calls_per_scenario * weak_points_per_step
    strong_validation = (
        scenario_count * validation_calls_per_scenario * strong_points_per_step
    )
    weak_preflight = preflight_steps_per_method * weak_points_per_step
    strong_preflight = preflight_steps_per_method * strong_points_per_step
    return {
        "scenario_count": scenario_count,
        "neural_method_count": 2,
        "optimizer_steps_per_method_scenario": steps,
        "development_optimizer_steps": scenario_count * 2 * steps,
        "preflight_optimizer_steps": 2 * preflight_steps_per_method,
        "maximum_optimizer_steps": scenario_count * 2 * steps + 2 * preflight_steps_per_method,
        "fv_space_cells": fv_space_cells,
        "maximum_fv_time_steps_per_scenario": maximum_fv_steps_per_scenario,
        "maximum_fv_time_steps": scenario_count * maximum_fv_steps_per_scenario,
        "maximum_fv_cell_updates": (
            scenario_count * maximum_fv_steps_per_scenario * fv_space_cells
        ),
        "validation_calls_per_method_scenario": validation_calls_per_scenario,
        "weak_face_points_per_step": weak_face_points_per_step,
        "boundary_points_per_step": boundary_points_per_step,
        "weak_total_points_per_step": weak_points_per_step,
        "strong_interior_points_per_step": strong_interior_points_per_step,
        "strong_total_points_per_step": strong_points_per_step,
        "weak_training_network_point_evaluations": weak_training,
        "weak_validation_network_point_evaluations": weak_validation,
        "weak_preflight_network_point_evaluations": weak_preflight,
        "maximum_weak_network_point_evaluations": weak_training + weak_validation + weak_preflight,
        "strong_training_network_point_evaluations": strong_training,
        "strong_validation_network_point_evaluations": strong_validation,
        "strong_preflight_network_point_evaluations": strong_preflight,
        "maximum_strong_network_point_evaluations": strong_training + strong_validation + strong_preflight,
        "maximum_all_neural_network_point_evaluations": (
            weak_training
            + weak_validation
            + weak_preflight
            + strong_training
            + strong_validation
            + strong_preflight
        ),
    }
