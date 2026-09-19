"""Falsify the current moving-shock CV diagnostics with exact weak solutions.

The server-only runner sends analytic entropy shocks, analytic anti-entropy
Rankine--Hugoniot discontinuities, and a 400-cell Godunov reconstruction through
one unchanged four-point Gauss control-volume evaluator.  It performs no neural
training and writes only a compact JSON summary and JSON-lines log.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
from numpy.typing import ArrayLike, NDArray

from cascade_pinn.physics import GodunovCTM, OpenBoundary
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.scenarios import RiemannProblem
from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    control_volume_mass_residuals_from_faces,
    gauss_legendre_unit,
    kruzkov_entropy_supremum_from_faces,
    triangular_flux_numpy,
)


SCHEMA_VERSION = "PINN-MOVING-SHOCK-EXACT-LOSS-ORACLE-v0.1"
SERVER_ACK = "GP1_EXACT_LOSS_ORACLE_ON_SERVER"
EVALUATOR_ID = "CURRENT_FOUR_POINT_GAUSS_CV_MASS_KRUZKOV_V01"

PHYSICAL_ARM = "ANALYTIC_ENTROPY_SHOCK"
ANTI_ENTROPY_ARM = "ANALYTIC_ANTI_ENTROPY_RH_DISCONTINUITY"
GODUNOV_ARM = "GODUNOV_400_CELL"
ARM_IDS = (PHYSICAL_ARM, ANTI_ENTROPY_ARM, GODUNOV_ARM)

STATUS_EVALUATOR_MISMATCH = "PAUSE_COMPARATOR_EVALUATOR_MISMATCH"
STATUS_PHYSICAL_REJECTED = "PAUSE_PHYSICAL_ORACLE_REJECTED"
STATUS_ANTI_ENTROPY_MISSED = "PAUSE_ANTI_ENTROPY_NOT_DETECTED"
STATUS_PASSED = "EXACT_LOSS_ORACLE_PASSED"
DECISION_STATUSES = (
    STATUS_EVALUATOR_MISMATCH,
    STATUS_PHYSICAL_REJECTED,
    STATUS_ANTI_ENTROPY_MISSED,
    STATUS_PASSED,
)

EXPECTED_SCENARIO_IDS = tuple(f"MS{index:02d}" for index in range(1, 17))
EXPECTED_BUDGET = {
    "training_runs": 0,
    "optimizer_steps": 0,
    "backward_passes": 0,
    "analytic_arms": 2,
    "analytic_face_sample_values": 65_536,
    "godunov_scenario_runs": 16,
    "godunov_steps_per_scenario": 120,
    "godunov_total_time_steps": 1_920,
    "godunov_cell_updates": 768_000,
    "godunov_face_sample_values": 32_768,
}


class OracleContractError(ValueError):
    """The frozen falsification design or one of its results drifted."""


@dataclass(frozen=True, slots=True)
class OracleScenario:
    scenario_id: str
    left_density: float
    right_density: float
    discontinuity: float

    def problem(self, fd: TriangularFundamentalDiagram) -> RiemannProblem:
        return RiemannProblem(
            fd=fd,
            left_density=self.left_density,
            right_density=self.right_density,
            discontinuity=self.discontinuity,
        )


@dataclass(frozen=True, slots=True)
class FrozenOracle:
    document: dict[str, Any]
    fd: TriangularFundamentalDiagram
    domain_length: float
    final_time: float
    scenarios: tuple[OracleScenario, ...]
    godunov_steps: int


@dataclass(frozen=True, slots=True)
class EvaluationFaces:
    bottom_x: NDArray[np.float64]
    bottom_t: NDArray[np.float64]
    top_x: NDArray[np.float64]
    top_t: NDArray[np.float64]
    left_x: NDArray[np.float64]
    left_t: NDArray[np.float64]
    right_x: NDArray[np.float64]
    right_t: NDArray[np.float64]
    quadrature_weights: NDArray[np.float64]
    width: float
    height: float


FieldSampler = Callable[[NDArray[np.float64], NDArray[np.float64]], NDArray[np.float64]]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise OracleContractError(f"{name} must equal {expected!r}")


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise OracleContractError(f"{key} must be an object")
    return value


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise OracleContractError(f"{name} must be a real number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise OracleContractError(f"{name} must be a real number") from exc
    if not math.isfinite(number) or (positive and number <= 0.0):
        raise OracleContractError(f"{name} must be finite and valid")
    return number


def _positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OracleContractError(f"{name} must be a positive integer")
    return value


def _load_scenarios(
    raw: object,
    *,
    fd: TriangularFundamentalDiagram,
    domain_length: float,
    final_time: float,
) -> tuple[OracleScenario, ...]:
    if not isinstance(raw, list):
        raise OracleContractError("scenarios must be an array")
    scenarios: list[OracleScenario] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise OracleContractError(f"scenarios[{index}] must be an object")
        scenario_id = item.get("scenario_id")
        if not isinstance(scenario_id, str):
            raise OracleContractError(f"scenarios[{index}].scenario_id must be text")
        scenario = OracleScenario(
            scenario_id=scenario_id,
            left_density=_finite(
                item.get("left_density"), name=f"{scenario_id}.left_density"
            ),
            right_density=_finite(
                item.get("right_density"), name=f"{scenario_id}.right_density"
            ),
            discontinuity=_finite(
                item.get("discontinuity"), name=f"{scenario_id}.discontinuity"
            ),
        )
        if not (
            0.0
            <= scenario.left_density
            < fd.critical_density
            < scenario.right_density
            <= fd.jam_density
        ):
            raise OracleContractError(f"{scenario_id} is not a cross-critical entropy shock")
        if not 0.0 < scenario.discontinuity < domain_length:
            raise OracleContractError(f"{scenario_id} discontinuity lies outside the road")
        problem = scenario.problem(fd)
        if problem.wave_type != "shock" or not (
            0.0 < problem.shock_position(final_time) < domain_length
        ):
            raise OracleContractError(f"{scenario_id} is not an in-domain moving shock")
        scenarios.append(scenario)
    _exact(
        tuple(item.scenario_id for item in scenarios),
        EXPECTED_SCENARIO_IDS,
        name="ordered scenario ids",
    )
    return tuple(scenarios)


def _derived_budget(
    *,
    scenario_count: int,
    nx: int,
    nt: int,
    q: int,
    godunov_cells: int,
    godunov_steps: int,
) -> dict[str, int]:
    face_values_per_arm_scenario = nx * nt * 4 * q
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "analytic_arms": 2,
        "analytic_face_sample_values": (
            scenario_count * 2 * face_values_per_arm_scenario
        ),
        "godunov_scenario_runs": scenario_count,
        "godunov_steps_per_scenario": godunov_steps,
        "godunov_total_time_steps": scenario_count * godunov_steps,
        "godunov_cell_updates": scenario_count * godunov_steps * godunov_cells,
        "godunov_face_sample_values": scenario_count * face_values_per_arm_scenario,
    }


def load_frozen_oracle(path: str | Path) -> FrozenOracle:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise OracleContractError(f"cannot read oracle config: {exc}") from exc
    if not isinstance(document, dict):
        raise OracleContractError("oracle config must be an object")

    _exact(document.get("schema_version"), SCHEMA_VERSION, name="schema_version")
    _exact(document.get("status"), "FIXED_BEFORE_FIRST_EXECUTION", name="status")
    _exact(document.get("scope"), "STATIC_DIAGNOSTIC_FALSIFICATION", name="scope")

    source_slices = document.get("source_vertical_slices")
    expected_sources = [
        {
            "experiment_id": "PINN-MOVING-SHOCK-DEVELOPMENT-v0.1",
            "scenario_ids": list(EXPECTED_SCENARIO_IDS[:8]),
        },
        {
            "experiment_id": "PINN-MOVING-SHOCK-COVERAGE-REVISION-v0.2",
            "scenario_ids": list(EXPECTED_SCENARIO_IDS[8:]),
        },
    ]
    _exact(source_slices, expected_sources, name="source_vertical_slices")

    problem = _mapping(document, "problem")
    _exact(problem.get("equation"), "rho_t + f(rho)_x = 0", name="problem.equation")
    _exact(
        problem.get("flux"),
        "min(v*rho, w*(rho_j-rho))",
        name="problem.flux",
    )
    fd_raw = _mapping(problem, "fundamental_diagram")
    fd = TriangularFundamentalDiagram(
        free_flow_speed=_finite(
            fd_raw.get("free_flow_speed"), name="free_flow_speed", positive=True
        ),
        congestion_wave_speed=_finite(
            fd_raw.get("congestion_wave_speed"),
            name="congestion_wave_speed",
            positive=True,
        ),
        jam_density=_finite(fd_raw.get("jam_density"), name="jam_density", positive=True),
    )
    domain_length = _finite(
        problem.get("domain_length"), name="domain_length", positive=True
    )
    final_time = _finite(problem.get("final_time"), name="final_time", positive=True)
    _exact(
        (fd.free_flow_speed, fd.congestion_wave_speed, fd.jam_density),
        (1.0, 0.5, 1.0),
        name="fundamental diagram",
    )
    _exact((domain_length, final_time), (1.0, 0.24), name="space-time domain")

    diagnostic = _mapping(document, "diagnostic")
    _exact(diagnostic.get("evaluator_id"), EVALUATOR_ID, name="diagnostic.evaluator_id")
    nx = _positive_int(
        diagnostic.get("control_volume_x_cells"), name="control_volume_x_cells"
    )
    nt = _positive_int(
        diagnostic.get("control_volume_t_cells"), name="control_volume_t_cells"
    )
    q = _positive_int(
        diagnostic.get("face_quadrature_order"), name="face_quadrature_order"
    )
    _exact((nx, nt, q), (16, 8, 4), name="current control-volume evaluator grid")
    _exact(
        diagnostic.get("mass_residual_function"),
        "control_volume_mass_residuals_from_faces",
        name="diagnostic.mass_residual_function",
    )
    _exact(
        diagnostic.get("entropy_function"),
        "kruzkov_entropy_supremum_from_faces",
        name="diagnostic.entropy_function",
    )
    _exact(
        diagnostic.get("normalization"),
        "JAM_DENSITY_TIMES_CONTROL_VOLUME_WIDTH",
        name="diagnostic.normalization",
    )
    _exact(
        _finite(
            diagnostic.get("entropy_positive_tolerance"),
            name="entropy_positive_tolerance",
            positive=True,
        ),
        1e-8,
        name="entropy_positive_tolerance",
    )
    _exact(
        _finite(
            diagnostic.get("physical_mass_normalized_absolute_max"),
            name="physical_mass_normalized_absolute_max",
            positive=True,
        ),
        0.001,
        name="physical_mass_normalized_absolute_max",
    )
    _exact(
        _positive_int(
            diagnostic.get("anti_entropy_positive_control_volumes_min_per_scenario"),
            name="anti_entropy_positive_control_volumes_min_per_scenario",
        ),
        1,
        name="anti-entropy detection minimum",
    )

    comparators = _mapping(document, "comparators")
    _exact(comparators.get("ordered_arms"), list(ARM_IDS), name="ordered comparator arms")
    _exact(
        comparators.get("anti_entropy_construction"),
        "SWAP_LEFT_AND_RIGHT_STATES_AND_USE_THEIR_RANKINE_HUGONIOT_SPEED",
        name="anti_entropy_construction",
    )
    _exact(
        comparators.get("godunov_reconstruction"),
        "CELL_AVERAGE_PIECEWISE_CONSTANT_ON_EACH_SPACE_TIME_SLAB",
        name="godunov_reconstruction",
    )
    godunov_cells = _positive_int(
        comparators.get("godunov_cells"), name="godunov_cells"
    )
    godunov_cfl = _finite(
        comparators.get("godunov_cfl"), name="godunov_cfl", positive=True
    )
    _exact((godunov_cells, godunov_cfl), (400, 0.8), name="Godunov comparator")
    dt = godunov_cfl * (domain_length / godunov_cells) / fd.maximum_wave_speed
    step_ratio = final_time / dt
    if not math.isclose(step_ratio, round(step_ratio), rel_tol=0.0, abs_tol=1e-12):
        raise OracleContractError("final_time is not an integer Godunov step count")
    godunov_steps = int(round(step_ratio))

    scenarios = _load_scenarios(
        document.get("scenarios"),
        fd=fd,
        domain_length=domain_length,
        final_time=final_time,
    )
    derived_budget = _derived_budget(
        scenario_count=len(scenarios),
        nx=nx,
        nt=nt,
        q=q,
        godunov_cells=godunov_cells,
        godunov_steps=godunov_steps,
    )
    _exact(derived_budget, EXPECTED_BUDGET, name="derived execution budget")
    _exact(document.get("budget"), EXPECTED_BUDGET, name="frozen execution budget")

    decision = _mapping(document, "decision")
    _exact(
        decision.get("ordered_fail_closed_statuses"),
        list(DECISION_STATUSES),
        name="ordered fail-closed statuses",
    )
    _exact(decision.get("gp1_decision_authorized"), False, name="gp1 authorization")
    _exact(
        decision.get("publication_claim_authorized"),
        False,
        name="publication authorization",
    )
    _exact(
        _mapping(document, "output_policy"),
        {
            "allowed_files": ["run-summary.json", "run.log"],
            "save_trajectories": False,
            "save_checkpoints": False,
        },
        name="output policy",
    )
    return FrozenOracle(document, fd, domain_length, final_time, scenarios, godunov_steps)


def _map_nodes(
    nodes: NDArray[np.float64], low: ArrayLike, high: ArrayLike
) -> NDArray[np.float64]:
    low_array = np.asarray(low, dtype=np.float64)
    high_array = np.asarray(high, dtype=np.float64)
    return 0.5 * (low_array[..., None] + high_array[..., None]) + 0.5 * (
        high_array[..., None] - low_array[..., None]
    ) * nodes


def build_evaluation_faces(spec: FrozenOracle) -> EvaluationFaces:
    """Reproduce the current runner's fixed evaluation-face construction."""

    diagnostic = spec.document["diagnostic"]
    nx = int(diagnostic["control_volume_x_cells"])
    nt = int(diagnostic["control_volume_t_cells"])
    q = int(diagnostic["face_quadrature_order"])
    nodes, weights = gauss_legendre_unit(q)
    x_edges = np.linspace(0.0, spec.domain_length, nx + 1)
    t_edges = np.linspace(0.0, spec.final_time, nt + 1)
    x_left, t_bottom = np.meshgrid(x_edges[:-1], t_edges[:-1], indexing="xy")
    x_right, t_top = np.meshgrid(x_edges[1:], t_edges[1:], indexing="xy")
    x_left = x_left.reshape(-1)
    x_right = x_right.reshape(-1)
    t_bottom = t_bottom.reshape(-1)
    t_top = t_top.reshape(-1)
    x_face = _map_nodes(nodes, x_left, x_right)
    t_face = _map_nodes(nodes, t_bottom, t_top)
    return EvaluationFaces(
        bottom_x=x_face,
        bottom_t=np.broadcast_to(t_bottom[:, None], x_face.shape),
        top_x=x_face,
        top_t=np.broadcast_to(t_top[:, None], x_face.shape),
        left_x=np.broadcast_to(x_left[:, None], t_face.shape),
        left_t=t_face,
        right_x=np.broadcast_to(x_right[:, None], t_face.shape),
        right_t=t_face,
        quadrature_weights=weights,
        width=spec.domain_length / nx,
        height=spec.final_time / nt,
    )


def evaluate_field_with_current_diagnostics(
    spec: FrozenOracle,
    faces: EvaluationFaces,
    sampler: FieldSampler,
) -> dict[str, Any]:
    """Apply the unchanged current mass and Kružkov diagnostic definitions."""

    face_values = [
        np.asarray(sampler(x, t), dtype=np.float64)
        for x, t in (
            (faces.bottom_x, faces.bottom_t),
            (faces.top_x, faces.top_t),
            (faces.left_x, faces.left_t),
            (faces.right_x, faces.right_t),
        )
    ]
    expected_shape = faces.bottom_x.shape
    if any(values.shape != expected_shape for values in face_values):
        raise OracleContractError("field sampler did not preserve the evaluation-face shape")
    all_values = np.concatenate([values.reshape(-1) for values in face_values])
    if not np.all(np.isfinite(all_values)):
        raise OracleContractError("field sampler returned non-finite density")
    if np.any(all_values < 0.0) or np.any(all_values > spec.fd.jam_density):
        raise OracleContractError("field sampler left the fundamental-diagram density domain")

    mass = control_volume_mass_residuals_from_faces(
        rho_bottom=face_values[0],
        rho_top=face_values[1],
        rho_left=face_values[2],
        rho_right=face_values[3],
        quadrature_weights=faces.quadrature_weights,
        widths=faces.width,
        heights=faces.height,
        fd=spec.fd,
    )
    entropy = kruzkov_entropy_supremum_from_faces(
        rho_bottom=face_values[0],
        rho_top=face_values[1],
        rho_left=face_values[2],
        rho_right=face_values[3],
        quadrature_weights=faces.quadrature_weights,
        widths=faces.width,
        heights=faces.height,
        fd=spec.fd,
    )
    normalizer = spec.fd.jam_density * faces.width
    normalized_mass = np.abs(mass) / normalizer
    normalized_entropy_positive = np.maximum(entropy / normalizer, 0.0)
    tolerance = float(spec.document["diagnostic"]["entropy_positive_tolerance"])
    return {
        "diagnostic_evaluator_id": EVALUATOR_ID,
        "face_sample_values": int(all_values.size),
        "control_volume_mass_balance": {
            "normalized_absolute_mean": float(np.mean(normalized_mass)),
            "normalized_absolute_max": float(np.max(normalized_mass)),
        },
        "entropy_violation": {
            "control_volume_count": int(normalized_entropy_positive.size),
            "positive_count_above_tolerance": int(
                np.count_nonzero(normalized_entropy_positive > tolerance)
            ),
            "positive_fraction_above_tolerance": float(
                np.mean(normalized_entropy_positive > tolerance)
            ),
            "mean_positive_part": float(np.mean(normalized_entropy_positive)),
            "p95_positive_part": float(
                np.quantile(normalized_entropy_positive, 0.95)
            ),
            "max_positive_part": float(np.max(normalized_entropy_positive)),
            "tolerance": tolerance,
        },
    }


def _rankine_hugoniot_sampler(
    spec: FrozenOracle,
    scenario: OracleScenario,
    *,
    swap_states: bool,
) -> tuple[FieldSampler, float]:
    left = scenario.right_density if swap_states else scenario.left_density
    right = scenario.left_density if swap_states else scenario.right_density
    flux = triangular_flux_numpy(np.array([left, right]), spec.fd)
    speed = float((flux[1] - flux[0]) / (right - left))

    def sampler(
        x: NDArray[np.float64], t: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        return np.where(x < scenario.discontinuity + speed * t, left, right)

    return sampler, speed


def _godunov_reconstruction_sampler(result: Any) -> FieldSampler:
    densities = np.asarray(result.densities, dtype=np.float64)
    dt = float(result.dt)
    dx = float(result.dx)
    n_steps = densities.shape[0] - 1
    n_cells = densities.shape[1]

    def sampler(
        x: NDArray[np.float64], t: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        time_index = np.floor(np.nextafter(t / dt, np.inf)).astype(np.int64)
        cell_index = np.floor(np.nextafter(x / dx, np.inf)).astype(np.int64)
        time_index = np.clip(time_index, 0, n_steps)
        cell_index = np.clip(cell_index, 0, n_cells - 1)
        return densities[time_index, cell_index]

    return sampler


def run_godunov_comparator(
    spec: FrozenOracle,
    faces: EvaluationFaces,
    scenario: OracleScenario,
) -> tuple[dict[str, Any], dict[str, int | float]]:
    comparator = spec.document["comparators"]
    n_cells = int(comparator["godunov_cells"])
    dx = spec.domain_length / n_cells
    dt = float(comparator["godunov_cfl"]) * dx / spec.fd.maximum_wave_speed
    solver = GodunovCTM(
        fd=spec.fd,
        length=spec.domain_length,
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            spec.fd,
            upstream_density=scenario.left_density,
            downstream_density=scenario.right_density,
        ),
    )
    initial = scenario.problem(spec.fd).exact_shock_cell_averages(
        solver.cell_edges, time=0.0
    )
    result = solver.run(initial, steps=spec.godunov_steps)
    metrics = evaluate_field_with_current_diagnostics(
        spec, faces, _godunov_reconstruction_sampler(result)
    )
    return metrics, {
        "cells": n_cells,
        "time_step": dt,
        "steps": spec.godunov_steps,
        "cell_updates": n_cells * spec.godunov_steps,
    }


def evaluate_scenario(
    spec: FrozenOracle,
    faces: EvaluationFaces,
    scenario: OracleScenario,
) -> dict[str, Any]:
    physical_sampler, physical_speed = _rankine_hugoniot_sampler(
        spec, scenario, swap_states=False
    )
    anti_sampler, anti_speed = _rankine_hugoniot_sampler(
        spec, scenario, swap_states=True
    )
    if not math.isclose(physical_speed, anti_speed, rel_tol=0.0, abs_tol=1e-15):
        raise OracleContractError("state swapping changed the Rankine--Hugoniot speed")
    physical = evaluate_field_with_current_diagnostics(spec, faces, physical_sampler)
    anti = evaluate_field_with_current_diagnostics(spec, faces, anti_sampler)
    godunov, godunov_cost = run_godunov_comparator(spec, faces, scenario)
    return {
        "scenario_id": scenario.scenario_id,
        "rankine_hugoniot_speed": physical_speed,
        "arms": {
            PHYSICAL_ARM: physical,
            ANTI_ENTROPY_ARM: anti,
            GODUNOV_ARM: godunov,
        },
        "godunov_cost": godunov_cost,
    }


def classify_results(spec: FrozenOracle, rows: list[dict[str, Any]]) -> dict[str, Any]:
    if [row.get("scenario_id") for row in rows] != list(EXPECTED_SCENARIO_IDS):
        raise OracleContractError("result rows do not cover the frozen ordered scenarios")
    route_mismatches: list[str] = []
    physical_rejections: list[str] = []
    anti_entropy_misses: list[str] = []
    entropy_tolerance = float(
        spec.document["diagnostic"]["entropy_positive_tolerance"]
    )
    mass_tolerance = float(
        spec.document["diagnostic"]["physical_mass_normalized_absolute_max"]
    )
    anti_minimum = int(
        spec.document["diagnostic"][
            "anti_entropy_positive_control_volumes_min_per_scenario"
        ]
    )
    for row in rows:
        scenario_id = str(row["scenario_id"])
        arms = row.get("arms")
        if not isinstance(arms, dict) or tuple(arms) != ARM_IDS:
            raise OracleContractError(f"{scenario_id} comparator arms drifted")
        for arm_id in ARM_IDS:
            if arms[arm_id].get("diagnostic_evaluator_id") != EVALUATOR_ID:
                route_mismatches.append(f"{scenario_id}:{arm_id}")
        physical = arms[PHYSICAL_ARM]
        if (
            float(physical["entropy_violation"]["max_positive_part"])
            > entropy_tolerance
            or float(
                physical["control_volume_mass_balance"]["normalized_absolute_max"]
            )
            > mass_tolerance
        ):
            physical_rejections.append(scenario_id)
        anti = arms[ANTI_ENTROPY_ARM]
        if (
            int(anti["entropy_violation"]["positive_count_above_tolerance"])
            < anti_minimum
        ):
            anti_entropy_misses.append(scenario_id)

    if route_mismatches:
        status = STATUS_EVALUATOR_MISMATCH
    elif physical_rejections:
        status = STATUS_PHYSICAL_REJECTED
    elif anti_entropy_misses:
        status = STATUS_ANTI_ENTROPY_MISSED
    else:
        status = STATUS_PASSED
    return {
        "status": status,
        "route_mismatches": route_mismatches,
        "physical_rejections": physical_rejections,
        "anti_entropy_misses": anti_entropy_misses,
        "gp1_decision_authorized": False,
        "publication_claim_authorized": False,
    }


def _observed_budget(rows: list[dict[str, Any]]) -> dict[str, int]:
    analytic_samples = 0
    godunov_samples = 0
    godunov_steps = 0
    godunov_updates = 0
    for row in rows:
        analytic_samples += int(row["arms"][PHYSICAL_ARM]["face_sample_values"])
        analytic_samples += int(row["arms"][ANTI_ENTROPY_ARM]["face_sample_values"])
        godunov_samples += int(row["arms"][GODUNOV_ARM]["face_sample_values"])
        godunov_steps += int(row["godunov_cost"]["steps"])
        godunov_updates += int(row["godunov_cost"]["cell_updates"])
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "analytic_arms": 2,
        "analytic_face_sample_values": analytic_samples,
        "godunov_scenario_runs": len(rows),
        "godunov_steps_per_scenario": (
            int(rows[0]["godunov_cost"]["steps"]) if rows else 0
        ),
        "godunov_total_time_steps": godunov_steps,
        "godunov_cell_updates": godunov_updates,
        "godunov_face_sample_values": godunov_samples,
    }


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(
        json.dumps(
            {"time_utc": _utc_now(), "event": event, **fields},
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )
    handle.flush()


def _require_server(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("the Godunov traffic evolution must run on a Linux server")
    if server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=(
            ROOT
            / "configs"
            / "physics"
            / "pinn_moving_shock_exact_loss_oracle_v0.1.json"
        ),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def run_oracle(
    spec: FrozenOracle,
    *,
    output_dir: Path,
    source_revision: str,
) -> dict[str, Any]:
    if not source_revision.strip():
        raise OracleContractError("source_revision must be non-empty")
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    faces = build_evaluation_faces(spec)
    rows: list[dict[str, Any]] = []
    log_path = output_dir / "run.log"
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(
            log_handle,
            "RUN_STARTED",
            experiment_id=spec.document["experiment_id"],
            source_revision=source_revision,
            planned_budget=EXPECTED_BUDGET,
        )
        for scenario in spec.scenarios:
            row = evaluate_scenario(spec, faces, scenario)
            rows.append(row)
            _log(
                log_handle,
                "SCENARIO_COMPLETED",
                scenario_id=scenario.scenario_id,
                analytic_physical_entropy_max=row["arms"][PHYSICAL_ARM][
                    "entropy_violation"
                ]["max_positive_part"],
                analytic_anti_entropy_positive_count=row["arms"][ANTI_ENTROPY_ARM][
                    "entropy_violation"
                ]["positive_count_above_tolerance"],
            )
        observed_budget = _observed_budget(rows)
        if observed_budget != EXPECTED_BUDGET:
            raise OracleContractError(
                f"observed budget drifted: {observed_budget!r}"
            )
        decision = classify_results(spec, rows)
        summary = {
            "schema_version": SCHEMA_VERSION,
            "experiment_id": spec.document["experiment_id"],
            "source_revision": source_revision,
            "completed_at_utc": _utc_now(),
            "status": decision["status"],
            "decision": decision,
            "planned_budget": EXPECTED_BUDGET,
            "observed_budget": observed_budget,
            "diagnostic_evaluator_id": EVALUATOR_ID,
            "scenarios": rows,
        }
        _write_json(output_dir / "run-summary.json", summary)
        _log(log_handle, "RUN_COMPLETED", status=decision["status"])
    return summary


def main() -> int:
    args = _parser().parse_args()
    _require_server(args.server_execution_ack)
    spec = load_frozen_oracle(args.config)
    run_oracle(
        spec,
        output_dir=args.output_dir,
        source_revision=args.source_revision,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
